from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models import Dish, Profile, Restaurant
from backend.app.schemas import BlockedDish, DishView, MenuResponse, RestaurantView, SearchFilters, SearchResponse, SearchResult
from backend.policy import dish_block, eta_minutes


def fail(code: str, message: str, suggestion: str, status: int = 400):
    raise HTTPException(status, detail={"code": code, "message": message, "suggestion": suggestion})


def dish_view(dish: Dish, eta: float) -> DishView:
    return DishView.model_validate({**{key: getattr(dish, key) for key in DishView.model_fields if key != "eta_minutes"},
                                    "eta_minutes": round(eta, 2)})


def search(db: Session, profile: Profile, filters: SearchFilters) -> SearchResponse:
    if filters.min_spice > filters.max_spice:
        fail("INVALID_FILTER", "Minimum spice exceeds maximum.", "Choose a valid spice range.")
    query = filters.query.strip().casefold()
    budget = filters.max_price if filters.max_price is not None else profile.budget
    rows = db.execute(select(Restaurant, Dish).join(Dish).where(Restaurant.city == profile.city)
                      .order_by(Restaurant.rating.desc(), Restaurant.id, Dish.rating.desc(), Dish.id))
    matches: dict[str, SearchResult] = {}
    over_budget = False
    for restaurant, dish in rows:
        if filters.cuisine.casefold() not in restaurant.cuisine.casefold():
            continue
        if query and query not in dish.name.casefold() and query not in {restaurant.name.casefold(), restaurant.cuisine.casefold()}:
            continue
        if dish_block(profile, restaurant, dish, filters.diet, filters.exclude_allergens):
            continue
        if filters.veg is not None and (dish.veg_type == "veg") != filters.veg:
            continue
        if filters.min_rating is not None and restaurant.rating < filters.min_rating:
            continue
        if not filters.min_spice <= dish.spice_level <= filters.max_spice:
            continue
        eta = eta_minutes(profile, restaurant, dish.prep_minutes)
        if filters.max_eta_minutes is not None and eta > filters.max_eta_minutes:
            continue
        if dish.price > budget:
            over_budget = True
            continue
        if restaurant.id not in matches:
            matches[restaurant.id] = SearchResult(**RestaurantView.model_validate(restaurant).model_dump(), dishes=[])
        if len(matches[restaurant.id].dishes) < 3:
            matches[restaurant.id].dishes.append(dish_view(dish, eta))
    warning = "Some matches exceed your default budget." if over_budget and filters.max_price is None else None
    return SearchResponse(restaurants=list(matches.values()), warning=warning)


def menu(db: Session, profile: Profile, restaurant_id: str) -> MenuResponse:
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None or restaurant.city != profile.city:
        fail("RESTAURANT_NOT_FOUND", "Restaurant unavailable in your city.", "Search your city.", 404)
    dishes = db.scalars(select(Dish).where(Dish.restaurant_id == restaurant_id).order_by(Dish.id))
    safe, blocked = [], []
    for dish in dishes:
        reason = dish_block(profile, restaurant, dish)
        if reason:
            blocked.append(BlockedDish(id=dish.id, name=dish.name, reason=reason))
        else:
            safe.append(dish_view(dish, eta_minutes(profile, restaurant, dish.prep_minutes)))
    return MenuResponse(restaurant=RestaurantView.model_validate(restaurant), dishes=safe, blocked=blocked)
