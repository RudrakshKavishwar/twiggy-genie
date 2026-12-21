import os
from datetime import datetime, time
from math import asin, cos, radians, sin, sqrt
from zoneinfo import ZoneInfo
from typing import Protocol

from backend.app.errors import fail
from backend.app.models import Dish, Profile, Restaurant
from backend.app.schemas import Diet, PreviewInput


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


class DietFacts(Protocol):
    veg_type: str
    jain_friendly: bool


def diet_allows(diet: str, dish: DietFacts) -> bool:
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

HIGH_VALUE_THRESHOLD = 2000


def total_price(items: list[tuple[Dish, int]]) -> int:
    return sum(dish.price * quantity for dish, quantity in items)


def check_quantity(quantity: int, *, allow_zero: bool = False) -> None:
    if not (0 if allow_zero else 1) <= quantity <= 20:
        fail("INVALID_QUANTITY", "Quantity must be between 1 and 20 (set 0 removes an item).",
             "Choose a valid quantity.")


def require_safe_dish(profile: Profile, restaurant: Restaurant, dish: Dish,
                      exclude_allergens: list[str] | None = None) -> None:
    reason = dish_block(profile, restaurant, dish, exclude_allergens=exclude_allergens)
    if reason:
        messages = {
            "OTHER_CITY": "Restaurant is outside your delivery city.",
            "RESTAURANT_CLOSED": "Restaurant is closed.",
            "DIET_RESTRICTION": "Dish conflicts with your diet.",
            "ALLERGEN_RESTRICTION": "Dish contains an excluded allergen.",
        }
        fail(reason, messages[reason], "Choose another safe dish or restaurant.")


def check_cart(profile: Profile, restaurant: Restaurant, items: list[tuple[Dish, int]],
               constraints: PreviewInput) -> None:
    if not items:
        fail("EMPTY_CART", "Your cart is empty.", "Add a dish first.")
    for dish, quantity in items:
        check_quantity(quantity)
        if dish.restaurant_id != restaurant.id:
            fail("REPLACE_CART_REQUIRED", "Cart contains dishes from different restaurants.",
                 "Choose dishes from one restaurant.")
        require_safe_dish(profile, restaurant, dish, constraints.exclude_allergens)
    if constraints.max_total is not None and total_price(items) > constraints.max_total:
        fail("BUDGET_EXCEEDED", "Cart total exceeds the requested maximum.", "Reduce the cart total.")
    eta = eta_minutes(profile, restaurant, max(dish.prep_minutes for dish, _ in items))
    if constraints.max_eta_minutes is not None and eta > constraints.max_eta_minutes:
        fail("ETA_EXCEEDED", "Estimated delivery exceeds the requested time.",
             "Choose faster dishes or a closer restaurant.")
