import os
from datetime import datetime, time
from math import asin, cos, radians, sin, sqrt
from zoneinfo import ZoneInfo

from backend.app.models import Dish, Profile, Restaurant
from backend.app.schemas import Diet


def restaurant_block(profile: Profile, restaurant: Restaurant) -> str | None:
    if restaurant.city != profile.city:
        return "OTHER_CITY"
    if not restaurant.is_open:
        return "RESTAURANT_CLOSED"
    if os.getenv("ENFORCE_OPEN_HOURS", "false").lower() == "true":
        start, end = map(time.fromisoformat, restaurant.open_hours.split("-"))
        now = datetime.now(ZoneInfo("Asia/Kolkata")).time()
        is_open = start <= now < end if start < end else now >= start or now < end
        if not is_open:
            return "RESTAURANT_CLOSED"
    return None


def diet_allows(diet: str, dish: Dish) -> bool:
    if diet == "jain":
        return dish.veg_type == "veg" and dish.jain_friendly
    allowed = {"veg": {"veg"}, "eggetarian": {"veg", "egg"}, "nonveg": {"veg", "egg", "nonveg"}}
    return dish.veg_type in allowed[diet]


def dish_block(profile: Profile, restaurant: Restaurant, dish: Dish,
               diet: Diet | None = None, exclude_allergens: list[str] | None = None) -> str | None:
    reason = restaurant_block(profile, restaurant)
    if reason:
        return reason
    if not diet_allows(profile.diet, dish) or (diet and not diet_allows(diet, dish)):
        return "DIET_RESTRICTION"
    allergens = set(profile.allergens) | set(exclude_allergens or [])
    if allergens.intersection(dish.allergens):
        return "ALLERGEN_RESTRICTION"
    return None


def eta_minutes(profile: Profile, restaurant: Restaurant, prep_minutes: int) -> float:
    lat1, lat2 = radians(profile.lat), radians(restaurant.lat)
    dlat = lat2 - lat1
    dlng = radians(restaurant.lng - profile.lng)
    a = sin(dlat / 2)**2 + cos(lat1) * cos(lat2) * sin(dlng / 2)**2
    km = 6371 * 2 * asin(sqrt(min(1, a)))
    return prep_minutes + km * 60 / float(os.getenv("DELIVERY_KMPH", "20"))
