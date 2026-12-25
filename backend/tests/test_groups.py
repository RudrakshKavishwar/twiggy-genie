import time
import json
import os
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from backend.app.db import ROOT, engine as configured_engine
from backend.app.main import create_app
from backend.app.models import Base, ChatSession, Dish, GroupCart, Restaurant
from backend.tests.test_phase2 import database, identity, owner as user_id, preview, place
from uuid import uuid4


def setup_group(engine, client, **options):
    owner = identity(client, diet="veg", allergens=[], budget=10000)
    with Session(engine) as db:
        rows = db.execute(select(Dish, Restaurant).join(Restaurant).where(
            Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True), Dish.veg_type == "veg",
            Restaurant.id.in_(select(Dish.restaurant_id).where(Dish.veg_type == "nonveg")))
            .order_by(Dish.price.desc())).all()
        dish, restaurant = next((d, r) for d, r in rows if "dairy" in d.allergens and d.price > 110)
        dish_id, restaurant_id = dish.id, restaurant.id
    response = client.post("/api/cart/items", headers=owner, json={"dish_id": dish_id, "quantity": 1})
    assert response.status_code == 200
    response = client.post("/api/groups", headers=owner, json=options)
    assert response.status_code == 200
    group = response.json()
    return owner, group, dish_id, restaurant_id


def join(client, group, **changes):
    headers = {"X-Group-Token": group["token"]}
    response = client.post("/api/groups/guest/join", headers=headers,
                           json={"name": "Friend", "diet": "nonveg", "allergens": [], **changes})
    assert response.status_code == 200
    return {**headers, "X-Group-Participant": response.json()["participant_token"]}


def test_group_permissions_and_expiry(database):
    engine, client = database
    owner, group, dish, _ = setup_group(engine, client)
    guest = join(client, group)
    other_owner, other_group, _, _ = setup_group(engine, client)
    assert client.get("/api/groups/guest/view", headers={**guest, "X-Group-Token": other_group["token"]}).status_code == 401
    assert client.get(f"/api/groups/{group['group_id']}/owner", headers=other_owner).status_code == 404
    assert client.post(f"/api/groups/{group['group_id']}/merge", headers=guest).status_code == 401
    assert client.get("/api/profile", headers=guest).status_code == 401
    view = client.get("/api/groups/guest/view", headers=guest).json()
    assert view["your_preferences"]["name"] == "Friend"
    assert not any(k in view for k in ("owner_id", "address", "phone", "orders", "profile"))
    assert "description" not in str(view).lower()
    assert client.post(f"/api/groups/{group['group_id']}/revoke", headers=owner).status_code == 200
    assert client.get("/api/groups/guest/view", headers=guest).status_code == 410
    with Session(engine) as db:
        row = db.get(GroupCart, other_group["group_id"])
        row.expires_at = time.time() - 1
        db.commit()
    assert client.post("/api/groups/guest/join", headers={"X-Group-Token": other_group["token"]},
                       json={"name": "F", "diet": "veg"}).status_code == 410


def test_group_allergy_diet_and_late_changes(database):
    engine, client = database
    owner, group, dish, restaurant = setup_group(engine, client)
    guest = join(client, group)
    assert client.put("/api/groups/guest/items", headers=guest, json={"dish_id": dish, "quantity": 1}).status_code == 200
    assert client.put("/api/groups/guest/profile", headers=guest,
                      json={"name": "Friend", "diet": "nonveg", "allergens": ["dairy"]}).status_code == 200
    view = client.get("/api/groups/guest/view", headers=guest).json()
    assert any(i["blocked_reason"] for i in view["items"])
    assert client.put("/api/groups/guest/items", headers=guest, json={"dish_id": dish, "quantity": 2}).status_code == 400
    assert client.post(f"/api/groups/{group['group_id']}/merge", headers=owner).status_code == 400
    with Session(engine) as db:
        nonveg = db.scalar(select(Dish.id).where(Dish.restaurant_id == restaurant, Dish.veg_type == "nonveg"))
    assert nonveg
    assert client.put("/api/groups/guest/items", headers=guest,
                      json={"dish_id": nonveg, "quantity": 1}).status_code == 400
    assert client.post("/api/orders/preview", headers=owner, json={}).status_code == 409


def test_group_merge_confirmation_and_high_value(database):
    engine, client = database
    owner, group, dish, _ = setup_group(engine, client)
    guest = join(client, group)
    quantity = 20
    assert client.put("/api/groups/guest/items", headers=guest, json={"dish_id": dish, "quantity": quantity}).status_code == 400
    assert client.put("/api/groups/guest/items", headers=guest, json={"dish_id": dish, "quantity": 19}).status_code == 200
    merged = client.post(f"/api/groups/{group['group_id']}/merge", headers=owner)
    assert merged.status_code == 200 and merged.json()["total"] > 2000
    ticket = preview(client, owner)
    assert ticket["requires_high_value_confirmation"]
    assert place(client, owner, ticket["confirmation_id"]).status_code == 409
    assert client.put("/api/groups/guest/items", headers=guest, json={"dish_id": dish, "quantity": 18}).status_code == 200
    assert place(client, owner, ticket["confirmation_id"], high_value_confirmed=True).status_code == 409
    assert client.post("/api/orders/preview", headers=owner, json={}).status_code == 409
    assert client.post(f"/api/groups/{group['group_id']}/merge", headers=owner).status_code == 200
    ticket = preview(client, owner)
    assert place(client, owner, ticket["confirmation_id"], high_value_confirmed=True).status_code == 200
    assert client.get("/api/groups/guest/view", headers=guest).status_code == 410


def test_group_concurrent_adds_and_budget(database):
    engine, client = database
    owner, group, dish, _ = setup_group(engine, client, max_total=1)
    guests = [join(client, group, name=f"Friend {i}") for i in range(4)]
    def add_one(headers):
        return client.put("/api/groups/guest/items", headers=headers, json={"dish_id": dish, "quantity": 1}).status_code
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(add_one, guests)) == [200] * 4
    view = client.get("/api/groups/guest/view", headers=guests[0]).json()
    assert sum(i["quantity"] for i in view["items"]) == 5
    response = client.post(f"/api/groups/{group['group_id']}/merge", headers=owner)
    assert response.status_code == 400 and response.json()["code"] == "BUDGET_EXCEEDED"


def test_group_inherits_private_chat_limits_and_rejects_other_restaurants(database):
    engine, client = database
    owner = identity(client, diet="veg", allergens=[], budget=10000)
    other = identity(client)
    with Session(engine) as db:
        dish = db.scalar(select(Dish).join(Restaurant).where(Restaurant.city == "Bengaluru",
                         Restaurant.is_open.is_(True), Dish.veg_type == "veg"))
        dish_id = dish.id
        foreign = db.scalar(select(Dish.id).join(Restaurant).where(Restaurant.city == "Pune"))
        sid = str(uuid4())
        db.add(ChatSession(id=sid, user_id=user_id(db, owner), state={
            "memory": {"limits": {"max_total": 1, "allergens": ["peanut"]}}}))
        db.commit()
    assert client.post("/api/cart/items", headers=owner, json={"dish_id": dish_id, "quantity": 1}).status_code == 200
    assert client.post("/api/groups", headers=other, json={"session_id": sid}).status_code in (400, 404)
    response = client.post("/api/groups", headers=owner, json={"session_id": sid, "max_total": 9999})
    assert response.status_code == 200
    group = response.json()
    guest = join(client, group)
    assert client.put("/api/groups/guest/items", headers=guest, json={"dish_id": foreign, "quantity": 1}).status_code == 400
    assert client.post(f"/api/groups/{group['group_id']}/merge", headers=owner).json()["code"] == "BUDGET_EXCEEDED"


@pytest.mark.skipif(os.getenv("RUN_POSTGRES_TESTS") != "1", reason="Requires explicit PostgreSQL test opt-in")
def test_postgres_group_concurrent_adds():
    assert configured_engine.dialect.name == "postgresql"
    schema = "test_group_" + uuid4().hex
    with configured_engine.begin() as connection:
        connection.execute(CreateSchema(schema))
    engine = configured_engine.execution_options(schema_translate_map={None: schema})
    try:
        Base.metadata.create_all(engine)
        restaurants = json.loads((ROOT / "data/restaurants.json").read_text(encoding="utf-8"))
        dishes = json.loads((ROOT / "data/dishes.json").read_text(encoding="utf-8"))
        restaurant = next(r for r in restaurants if r["city"] == "Bengaluru" and r["is_open"]
                          and any(d["restaurant_id"] == r["id"] and d["veg_type"] == "veg"
                                  and "dairy" in d["allergens"] and d["price"] > 110 for d in dishes)
                          and any(d["restaurant_id"] == r["id"] and d["veg_type"] == "nonveg" for d in dishes))
        restaurant.pop("description", None)
        with Session(engine) as db, db.begin():
            db.add(Restaurant(**restaurant))
            db.flush()
            db.add_all(Dish(**d) for d in dishes if d["restaurant_id"] == restaurant["id"])
        client = TestClient(create_app(engine))
        try:
            test_group_concurrent_adds_and_budget((engine, client))
        finally:
            client.close()
    finally:
        with configured_engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))
