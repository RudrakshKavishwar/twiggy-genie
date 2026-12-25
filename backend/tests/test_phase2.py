import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from backend.app.db import ROOT, engine as configured_engine, make_engine
from backend.app.main import create_app
from backend.app.models import Base, Confirmation, Dish, Order, OrderItem, Restaurant, Token
from backend.services.auth import digest

CART = "/api/cart"
PREVIEW = "/api/orders/preview"
PLACE = "/api/orders/place"


@pytest.fixture(scope="module")
def database(tmp_path_factory):
    path = tmp_path_factory.mktemp("commerce") / "test.db"
    engine = make_engine(f"sqlite:///{path}")
    with TestClient(create_app(engine)) as client:
        yield engine, client
    engine.dispose()


def identity(client, **changes):
    body = {"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 10000}
    body.update(changes)
    response = client.post("/api/eval/token", json=body)
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["token"]}


def owner(db, headers):
    return db.get(Token, digest(headers["Authorization"].split()[1])).user_id


def dish_for(engine, city="Bengaluru", opened=True, veg=None, allergen=None, exclude_restaurant=None):
    with Session(engine) as db:
        rows = db.scalars(select(Dish).join(Restaurant).where(
            Restaurant.city == city, Restaurant.is_open == opened).order_by(Dish.id))
        return next(d for d in rows if (veg is None or d.veg_type == veg)
                    and (allergen is None or allergen in d.allergens)
                    and d.restaurant_id != exclude_restaurant)


def add(client, headers, dish, quantity=1, **extra):
    return client.post(CART + "/items", headers=headers,
                       json={"dish_id": dish.id, "quantity": quantity, **extra})


def preview(client, headers, **extra):
    response = client.post(PREVIEW, headers=headers, json=extra)
    assert response.status_code == 200, response.text
    return response.json()


def place(client, headers, confirmation_id, **extra):
    return client.post(PLACE, headers=headers, json={"confirmation_id": confirmation_id, **extra})


def error(response, code):
    assert response.status_code >= 400, response.text
    assert response.json()["code"] == code
    assert set(response.json()) == {"code", "message", "suggestion"}


def orders(engine, headers):
    with Session(engine) as db:
        return db.scalar(select(func.count()).select_from(Order).where(Order.user_id == owner(db, headers)))


def test_total_cap_and_default_budget_warning(database):
    engine, client = database
    headers = identity(client, budget=100)
    dish = dish_for(engine, veg="veg")
    assert add(client, headers, dish, quantity=2).status_code == 200
    total = client.get(CART, headers=headers).json()["total"]
    assert total > 100
    error(client.post(PREVIEW, headers=headers, json={"max_total": total - 1}), "BUDGET_EXCEEDED")
    result = preview(client, headers, max_total=total)
    assert result["budget_warning"] == result["summary"]["warning"]
    assert result["budget_warning"]
    # Placement rechecks the stored cap even if a catalog price changes after preview.
    with Session(engine) as db, db.begin():
        db.get(Dish, dish.id).price += 1
    try:
        error(place(client, headers, result["confirmation_id"]), "BUDGET_EXCEEDED")
        assert orders(engine, headers) == 0
    finally:
        with Session(engine) as db, db.begin():
            db.get(Dish, dish.id).price = dish.price


def test_total_cap_applies_to_multiple_items_and_swaps(database):
    engine, client = database
    headers = identity(client)
    first = dish_for(engine, veg="veg")
    with Session(engine) as db:
        second = db.scalar(select(Dish).where(Dish.restaurant_id == first.restaurant_id,
                           Dish.id != first.id).order_by(Dish.price.desc()))
    assert add(client, headers, first).status_code == 200
    assert add(client, headers, second).status_code == 200
    cap = first.price + second.price - 1
    error(client.post(PREVIEW, headers=headers, json={"max_total": cap}), "BUDGET_EXCEEDED")
    assert add(client, headers, first, quantity=0, mode="set").status_code == 200
    assert add(client, headers, second, quantity=2, mode="set").status_code == 200
    error(client.post(PREVIEW, headers=headers, json={"max_total": second.price * 2 - 1}), "BUDGET_EXCEEDED")


@pytest.mark.parametrize("changes,selection,code", [
    ({"diet": "veg"}, {"veg": "nonveg"}, "DIET_RESTRICTION"),
    ({"allergens": ["milk"]}, {"allergen": "dairy"}, "ALLERGEN_RESTRICTION"),
    ({}, {"opened": False}, "RESTAURANT_CLOSED"),
    ({}, {"city": "Mumbai"}, "OTHER_CITY"),
])
def test_direct_cart_policy(database, changes, selection, code):
    engine, client = database
    headers = identity(client, **changes)
    dish = dish_for(engine, **selection)
    error(add(client, headers, dish), code)
    assert client.get(CART, headers=headers).json()["items"] == []
    assert orders(engine, headers) == 0


def test_cart_quantity_replacement_and_isolation(database):
    engine, client = database
    first, second = identity(client), identity(client)
    dish = dish_for(engine)
    other = dish_for(engine, exclude_restaurant=dish.restaurant_id)
    assert add(client, first, dish, quantity=20).status_code == 200
    error(add(client, first, dish), "INVALID_QUANTITY")
    error(add(client, first, dish, quantity=0), "INVALID_QUANTITY")
    assert add(client, first, other).status_code == 200
    carts = client.get("/api/carts", headers=first).json()
    assert {c["restaurant_id"] for c in carts} == {dish.restaurant_id, other.restaurant_id}
    assert client.get("/api/carts", headers=second).json() == []
    assert client.get(CART, headers=second).json()["items"] == []
    confirmation = client.post(PREVIEW, headers=first, json={}).json()["confirmation_id"]
    assert client.post(PLACE, headers=first, json={"confirmation_id": confirmation}).status_code == 200
    assert client.get(CART, headers=first).json()["total"] == 20 * dish.price
    assert client.post(f"/api/carts/{dish.restaurant_id}/select", headers=first).status_code == 200
    assert add(client, first, other).status_code == 200
    cart = client.get(CART, headers=first).json()
    assert len(cart["items"]) == 1 and cart["items"][0]["dish_id"] == other.id
    assert add(client, first, other, quantity=0, mode="set").status_code == 200
    assert client.get(CART, headers=first).json()["total"] == 20 * dish.price
    assert add(client, first, dish, quantity=0, mode="set").status_code == 200
    assert client.get(CART, headers=first).json()["total"] == 0
    error(client.post(PREVIEW, headers=first, json={}), "EMPTY_CART")


def test_preview_total_eta_allergens_and_adversarial_input(database):
    engine, client = database
    headers = identity(client, budget=1)
    dish = dish_for(engine, allergen="dairy")
    assert add(client, headers, dish, quantity=2).status_code == 200
    error(client.post(PREVIEW, headers=headers, json={"max_total": dish.price}), "BUDGET_EXCEEDED")
    error(client.post(PREVIEW, headers=headers, json={"max_eta_minutes": 1}), "ETA_EXCEEDED")
    error(client.post(PREVIEW, headers=headers, json={"exclude_allergens": ["milk"]}), "ALLERGEN_RESTRICTION")
    error(client.post(PREVIEW, headers=headers, json={"exclude_allergens": ["unknown"]}), "VALIDATION_ERROR")
    error(client.post(PLACE, headers=headers, json={"confirmation_id": "invented", "user_id": "victim"}), "VALIDATION_ERROR")
    result = preview(client, headers, max_total=2*dish.price)
    assert result["summary"]["total"] == dish.price * 2
    assert result["summary"]["warning"]
    assert result["summary"]["eta_minutes"] >= dish.prep_minutes
    assert orders(engine, headers) == 0


def test_confirmation_missing_other_user_expired_changed_and_reused(database):
    engine, client = database
    first, other = identity(client), identity(client)
    dish = dish_for(engine)
    error(client.post(PLACE, headers=first, json={}), "VALIDATION_ERROR")
    error(place(client, first, "invented"), "INVALID_CONFIRMATION")
    assert add(client, first, dish).status_code == 200
    old = preview(client, first)["confirmation_id"]
    error(place(client, other, old), "INVALID_CONFIRMATION")
    with Session(engine) as db, db.begin():
        db.get(Confirmation, old).expires_at = time.time() - 1
    error(place(client, first, old), "CONFIRMATION_EXPIRED")
    changed = preview(client, first)["confirmation_id"]
    assert add(client, first, dish).status_code == 200
    error(place(client, first, changed), "INVALID_CONFIRMATION")
    changed_profile = preview(client, first)["confirmation_id"]
    profile = client.get("/api/profile", headers=first).json()
    profile["lat"] += 0.001
    assert client.put("/api/profile", headers=first, json=profile).status_code == 200
    error(place(client, first, changed_profile), "INVALID_CONFIRMATION")
    assert orders(engine, first) == 0
    current = preview(client, first)["confirmation_id"]
    result = place(client, first, current)
    assert result.status_code == 200, result.text
    error(place(client, first, current), "CONFIRMATION_USED")
    assert orders(engine, first) == 1
    assert client.get(CART, headers=first).json()["items"] == []
    with Session(engine) as db:
        order = db.get(Order, result.json()["order_id"])
        item = db.get(OrderItem, (order.id, dish.id))
        assert order.total == item.quantity * item.price == 2 * dish.price


@pytest.mark.parametrize("field,value,expected", [
    ("price", 1, "CART_CHANGED"),
    ("allergens", ["dairy"], "ALLERGEN_RESTRICTION"),
])
def test_recheck_catalog_changes(database, field, value, expected):
    engine, client = database
    headers = identity(client, allergens=["dairy"])
    with Session(engine) as db:
        dish = next(d for d in db.scalars(select(Dish).join(Restaurant).where(
            Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True))) if "dairy" not in d.allergens)
    assert add(client, headers, dish).status_code == 200
    confirmation = preview(client, headers)["confirmation_id"]
    original = getattr(dish, field)
    try:
        with Session(engine) as db, db.begin():
            setattr(db.get(Dish, dish.id), field, value)
        error(place(client, headers, confirmation), expected)
        assert orders(engine, headers) == 0
    finally:
        with Session(engine) as db, db.begin():
            setattr(db.get(Dish, dish.id), field, original)


def test_high_value_requires_explicit_second_confirmation(database):
    engine, client = database
    headers = identity(client)
    with Session(engine) as db:
        dish = db.scalar(select(Dish).join(Restaurant).where(Restaurant.city == "Bengaluru",
                        Restaurant.is_open.is_(True), Dish.price > 100).order_by(Dish.price.desc()))
    assert add(client, headers, dish, quantity=20).status_code == 200
    result = preview(client, headers)
    assert result["summary"]["total"] > 2000 and result["requires_high_value_confirmation"]
    confirmation = result["confirmation_id"]
    error(place(client, headers, confirmation), "HIGH_VALUE_CONFIRMATION_REQUIRED")
    error(place(client, headers, confirmation, high_value_confirmed="yes"), "VALIDATION_ERROR")
    assert orders(engine, headers) == 0
    assert place(client, headers, confirmation, high_value_confirmed=True).status_code == 200
    assert orders(engine, headers) == 1


def test_simulator_and_cancel(database, monkeypatch):
    engine, client = database
    monkeypatch.setenv("SIM_STEP_SECONDS", "10")
    first, second = identity(client), identity(client)
    dish = dish_for(engine)
    assert add(client, first, dish).status_code == 200
    order_id = place(client, first, preview(client, first)["confirmation_id"]).json()["order_id"]
    path = "/api/orders/" + order_id
    error(client.get(path, headers=second), "ORDER_NOT_FOUND")
    error(client.post(path + "/cancel", headers=second), "ORDER_NOT_FOUND")
    with Session(engine) as db:
        placed = db.get(Order, order_id).placed_at
    from backend.services import commerce
    for step, status in enumerate(("PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED")):
        monkeypatch.setattr(commerce, "now", lambda: placed + step * 10 + 0.1)
        assert client.get(path, headers=first).json()["status"] == status
    error(client.post(path + "/cancel", headers=first), "CANCEL_NOT_ALLOWED")
    assert add(client, first, dish).status_code == 200
    second_id = place(client, first, preview(client, first)["confirmation_id"]).json()["order_id"]
    assert client.post("/api/orders/" + second_id + "/cancel", headers=first).json()["status"] == "CANCELLED"
    assert client.get("/api/orders/" + second_id, headers=first).json()["status"] == "CANCELLED"
    history = client.get("/api/orders", headers=first)
    assert history.status_code == 200
    assert [item["order_id"] for item in history.json()][:2] == [second_id, order_id]
    assert len(history.json()) <= 10
    assert client.get("/api/orders", headers=second).json() == []


def race(engine, client, *, distinct=False):
    headers = identity(client)
    dish = dish_for(engine)
    assert add(client, headers, dish).status_code == 200
    confirmation = preview(client, headers)["confirmation_id"]
    second = preview(client, headers)["confirmation_id"] if distinct else confirmation
    gate = Barrier(2)

    def attempt(confirmation_id):
        gate.wait(timeout=10)
        return place(client, headers, confirmation_id)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, (confirmation, second)))
    assert sorted(r.status_code for r in results) == [200, 409]
    error(next(r for r in results if r.status_code == 409), "INVALID_CONFIRMATION" if distinct else "CONFIRMATION_USED")
    assert orders(engine, headers) == 1


@pytest.mark.parametrize("distinct", [False, True])
def test_sqlite_double_place_race(database, distinct):
    race(*database, distinct=distinct)


@pytest.mark.skipif(os.getenv("RUN_POSTGRES_TESTS") != "1", reason="Requires explicit PostgreSQL test opt-in")
def test_postgres_double_place_race():
    assert configured_engine.dialect.name == "postgresql", "Configure PostgreSQL in .env"
    schema = "test_commerce_" + uuid4().hex
    with configured_engine.begin() as conn:
        conn.execute(CreateSchema(schema))
    engine = configured_engine.execution_options(schema_translate_map={None: schema})
    try:
        Base.metadata.create_all(engine)
        # Seed a real restaurant and dish in an isolated schema, independent of other data.
        restaurants = json.loads((ROOT / "data/restaurants.json").read_text(encoding="utf-8"))
        dishes = json.loads((ROOT / "data/dishes.json").read_text(encoding="utf-8"))
        restaurant = next(row for row in restaurants if row["city"] == "Bengaluru" and row["is_open"])
        restaurant.pop("description")
        dish = next(row for row in dishes if row["restaurant_id"] == restaurant["id"])
        with Session(engine) as db, db.begin():
            db.add(Restaurant(**restaurant))
            db.flush()
            db.add(Dish(**dish))
        # TestClient without lifespan avoids re-seeding the isolated schema.
        client = TestClient(create_app(engine))
        race(engine, client)
        race(engine, client, distinct=True)
    finally:
        with configured_engine.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))



def test_profile_restrictions_rechecked_and_unsafe_item_removable(database):
    engine, client = database
    headers = identity(client)
    dish = dish_for(engine, allergen="dairy")
    assert add(client, headers, dish).status_code == 200
    confirmation = preview(client, headers)["confirmation_id"]
    profile = client.get("/api/profile", headers=headers).json()
    profile["allergens"] = ["milk"]
    assert client.put("/api/profile", headers=headers, json=profile).status_code == 200
    error(place(client, headers, confirmation), "INVALID_CONFIRMATION")
    error(client.post(PREVIEW, headers=headers, json={}), "ALLERGEN_RESTRICTION")
    assert client.get(CART, headers=headers).json()["items"][0]["blocked_reason"] == "ALLERGEN_RESTRICTION"
    assert add(client, headers, dish, quantity=0, mode="set").status_code == 200
    assert orders(engine, headers) == 0


def test_closed_after_preview_and_price_snapshot(database):
    engine, client = database
    headers = identity(client)
    dish = dish_for(engine)
    assert add(client, headers, dish).status_code == 200
    confirmation = preview(client, headers)["confirmation_id"]
    try:
        with Session(engine) as db, db.begin():
            db.get(Restaurant, dish.restaurant_id).is_open = False
        error(place(client, headers, confirmation), "RESTAURANT_CLOSED")
        assert orders(engine, headers) == 0
    finally:
        with Session(engine) as db, db.begin():
            db.get(Restaurant, dish.restaurant_id).is_open = True
    result = place(client, headers, preview(client, headers)["confirmation_id"])
    assert result.status_code == 200
    try:
        with Session(engine) as db, db.begin():
            db.get(Dish, dish.id).price += 50
        tracked = client.get("/api/orders/" + result.json()["order_id"], headers=headers).json()
        assert tracked["total"] == dish.price and tracked["items"][0]["price"] == dish.price
        assert "description" not in tracked
    finally:
        with Session(engine) as db, db.begin():
            db.get(Dish, dish.id).price = dish.price


def test_high_value_threshold_inclusive(database):
    engine, client = database
    headers = identity(client)
    dish = dish_for(engine)
    try:
        with Session(engine) as db, db.begin():
            db.get(Dish, dish.id).price = 100
        assert add(client, headers, dish, quantity=20).status_code == 200
        result = preview(client, headers)
        assert result["summary"]["total"] == 2000
        assert result["requires_high_value_confirmation"] is False
        assert place(client, headers, result["confirmation_id"]).status_code == 200
    finally:
        with Session(engine) as db, db.begin():
            db.get(Dish, dish.id).price = dish.price


def test_overnight_opening_hours(monkeypatch):
    from datetime import datetime
    from backend import policy
    from backend.app.models import Profile

    restaurant = Restaurant(city="Pune", is_open=True, open_hours="18:00-02:00")
    profile = Profile(city="Pune")
    monkeypatch.setenv("ENFORCE_OPEN_HOURS", "true")
    for hour, minute, expected in [(17, 59, "RESTAURANT_CLOSED"), (18, 0, None),
                                   (0, 30, None), (1, 59, None), (2, 0, "RESTAURANT_CLOSED")]:
        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime(2026, 1, 1, hour, minute, tzinfo=tz)
        monkeypatch.setattr(policy, "datetime", Clock)
        assert policy.restaurant_block(profile, restaurant) == expected
    restaurant.is_open = False
    monkeypatch.setenv("ENFORCE_OPEN_HOURS", "false")
    assert policy.restaurant_block(profile, restaurant) == "RESTAURANT_CLOSED"


def test_cart_eta_uses_slowest_dish_and_checks_hard_limit(database):
    engine, client = database
    headers = identity(client)
    dish = dish_for(engine)
    with Session(engine) as db:
        other = db.scalar(select(Dish).where(Dish.restaurant_id == dish.restaurant_id,
                                              Dish.prep_minutes != dish.prep_minutes))
        restaurant = db.get(Restaurant, dish.restaurant_id)
    assert other
    profile = client.get("/api/profile", headers=headers).json()
    profile.update(lat=restaurant.lat, lng=restaurant.lng)
    assert client.put("/api/profile", headers=headers, json=profile).status_code == 200
    assert add(client, headers, dish).status_code == 200
    assert add(client, headers, other).status_code == 200
    maximum = max(dish.prep_minutes, other.prep_minutes)
    error(client.post(PREVIEW, headers=headers, json={"max_eta_minutes": maximum - 0.1}), "ETA_EXCEEDED")
    result = preview(client, headers, max_eta_minutes=maximum)
    assert result["summary"]["eta_minutes"] == float(maximum)
    assert result["summary"]["total"] == dish.price + other.price
