"""Time and weather hints rank only policy-checked catalog dishes."""
from datetime import datetime
from time import time
from zoneinfo import ZoneInfo

import httpx
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from backend.app.models import Dish, Profile, Restaurant, WeatherCache
from backend.app.schemas import DishView
from backend.policy import dish_block, eta_minutes
from backend.services.catalog import dish_view

TTL = 15 * 60
KEYWORDS = {
    "breakfast": ("dosa", "idli", "vada", "poha", "paratha"),
    "lunch": ("rice", "thali", "curry", "roti", "paneer"),
    "snack": ("chaat", "samosa", "vada", "sandwich", "tikka"),
    "dinner": ("curry", "rice", "thali", "roti", "paneer"),
    "late night": ("rice", "noodles", "sandwich", "dosa"),
}
WARM = ("soup", "curry", "chai", "khichdi", "soup", "roti")


def time_bucket(hour: int) -> str:
    if 5 <= hour < 11:
        return "breakfast"
    if 11 <= hour < 15:
        return "lunch"
    if 15 <= hour < 18:
        return "snack"
    if 18 <= hour < 23:
        return "dinner"
    return "late night"


class Suggestion(BaseModel):
    dish: DishView
    restaurant_id: str
    restaurant_name: str
    reason: str


class Suggestions(BaseModel):
    period: str
    weather: str | None
    suggestions: list[Suggestion]


def weather(db: Session, city: str, now: float) -> str | None:
    cached = db.get(WeatherCache, city)
    if cached and 0 <= now - cached.fetched_at < TTL:
        code, temperature = cached.weather_code, cached.temperature
    else:
        coords = db.execute(select(func.avg(Restaurant.lat), func.avg(Restaurant.lng))
                            .where(Restaurant.city == city)).one()
        if None in coords:
            return None
        try:
            response = httpx.get("https://api.open-meteo.com/v1/forecast",
                                 params={"latitude": float(coords[0]), "longitude": float(coords[1]),
                                         "current": "temperature_2m,weather_code"}, timeout=3)
            response.raise_for_status()
            current = response.json()["current"]
            code, temperature = int(current["weather_code"]), float(current["temperature_2m"])
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return None
        insert = pg_insert if db.bind.dialect.name == "postgresql" else sqlite_insert
        statement = insert(WeatherCache).values(city=city, weather_code=code, temperature=temperature, fetched_at=now)
        db.execute(statement.on_conflict_do_update(index_elements=["city"], set_={
            "weather_code": code, "temperature": temperature, "fetched_at": now}))
        db.commit()
    if code in {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99}:
        return "Rainy"
    if code in {71, 73, 75, 77, 85, 86}:
        return "Snowy"
    if temperature <= 18:
        return "Cool"
    if temperature >= 33:
        return "Hot"
    return "Clear" if code <= 1 else "Cloudy"


def suggest(db: Session, profile: Profile, now: float | None = None) -> Suggestions:
    now = time() if now is None else now
    period = time_bucket(datetime.fromtimestamp(now, ZoneInfo("Asia/Kolkata")).hour)
    condition = weather(db, profile.city, now)
    words = (WARM if condition in {"Rainy", "Cool"} else ()) + KEYWORDS[period]
    rows = db.execute(select(Restaurant, Dish).join(Dish).where(
        Restaurant.city == profile.city, Restaurant.is_open.is_(True)))
    safe = []
    for restaurant, dish in rows:
        if dish.price > profile.budget or dish_block(profile, restaurant, dish):
            continue
        name = dish.name.casefold()
        score = sum(word in name for word in words)
        safe.append((score, dish.rating, restaurant, dish))
    safe.sort(key=lambda row: (-row[0], -row[1], row[3].id))
    result, seen = [], set()
    reason = f"{condition} {period} in {profile.city}" if condition else f"{period.capitalize()} in {profile.city}"
    for _, _, restaurant, dish in safe:
        if dish.name.casefold() in seen:
            continue
        seen.add(dish.name.casefold())
        result.append(Suggestion(dish=dish_view(dish, eta_minutes(profile, restaurant, dish.prep_minutes)),
                                 restaurant_id=restaurant.id, restaurant_name=restaurant.name,
                                 reason=reason + "."))
        if len(result) == 4:
            break
    return Suggestions(period=period, weather=condition, suggestions=result)
