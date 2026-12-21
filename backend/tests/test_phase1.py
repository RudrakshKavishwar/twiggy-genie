import json
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.db import make_engine
from backend.app.main import create_app
from backend.app.models import Dish, Profile, Restaurant, Token, User
from backend.policy import diet_allows
from backend.services.auth import digest


@pytest.fixture(scope="module")
def database():
    engine = make_engine("sqlite:///:memory:")
    with TestClient(create_app(engine)) as client:
        yield engine, client
    engine.dispose()


def token(client, **changes):
    body = {"diet": "veg", "allergens": ["nuts"], "city": "Bangalore", "budget": 500}
    body.update(changes)
    response = client.post("/api/eval/token", json=body)
    assert response.status_code == 200, response.text
    assert set(response.json()) == {"token"}
    return {"Authorization": "Bearer " + response.json()["token"]}


def test_seed_and_eval_identity(database):
    engine, client = database
    first, second = token(client), token(client, city="Bombay", diet="jain")
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Restaurant)) == 120
        assert db.scalar(select(func.count()).select_from(Dish)) == 3000
        assert db.scalar(select(func.count()).select_from(User)) == 2
        stored = db.get(Token, digest(first["Authorization"].split()[1]))
        assert stored and stored.expires_at > time.time()
        profile = db.get(Profile, stored.user_id)
        lat, lng = db.execute(select(func.avg(Restaurant.lat), func.avg(Restaurant.lng))
                              .where(Restaurant.city == "Bengaluru")).one()
        assert profile.lat == pytest.approx(lat)
        assert profile.lng == pytest.approx(lng)
    assert client.get("/api/profile", headers=first).json()["allergens"] == ["peanut", "tree_nut"]
    assert client.get("/api/profile", headers=second).json()["city"] == "Mumbai"
    assert client.get("/api/profile").status_code == 401


@pytest.mark.parametrize("change", [{"allergens": ["unknown"]}, {"city": "Unknown"}, {"diet": "anything"}])
def test_validation(database, change):
    _, client = database
    body = {"diet": "veg", "allergens": [], "city": "Pune", "budget": 300}
    body.update(change)
    result = client.post("/api/eval/token", json=body)
    assert result.status_code == 422
    assert set(result.json()) == {"code", "message", "suggestion"}


@pytest.mark.parametrize("diet,allowed", [
    ("veg", {"veg"}), ("jain", {"veg"}), ("eggetarian", {"veg", "egg"}),
    ("nonveg", {"veg", "egg", "nonveg"}),
])
def test_diet_matrix(diet, allowed):
    for kind in ("veg", "egg", "nonveg"):
        for jain in (False, True):
            dish = Dish(veg_type=kind, jain_friendly=jain)
            assert diet_allows(diet, dish) == (kind in allowed and (diet != "jain" or jain))


def test_search_and_menu(database):
    engine, client = database
    headers = token(client, allergens=["milk", "prawn"], budget=400)
    result = client.get("/api/restaurants/search", headers=headers,
                        params={"max_price": 350, "min_spice": 1, "max_spice": 4, "max_eta_minutes": 60})
    assert result.status_code == 200, result.text
    assert result.json()["restaurants"]
    for restaurant in result.json()["restaurants"]:
        assert restaurant["city"] == "Bengaluru" and restaurant["is_open"]
        assert len(restaurant["dishes"]) <= 3
        for dish in restaurant["dishes"]:
            assert dish["veg_type"] == "veg"
            assert not {"dairy", "shellfish"}.intersection(dish["allergens"])
            assert dish["price"] <= 350 and 1 <= dish["spice_level"] <= 4
            assert dish["eta_minutes"] <= 60
    assert "description" not in result.text
    with Session(engine) as db:
        closed = db.scalar(select(Restaurant).where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(False)))
        other = db.scalar(select(Restaurant).where(Restaurant.city != "Bengaluru"))
        opened = db.scalar(select(Restaurant).where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True)))
        menu = client.get(f"/api/restaurants/{opened.id}/menu", headers=headers).json()
        assert len(menu["dishes"]) + len(menu["blocked"]) == 25
        assert menu["blocked"]
        assert all(not {"dairy", "shellfish"}.intersection(dish["allergens"]) for dish in menu["dishes"])
        assert "description" not in json.dumps(menu)
        assert client.get(f"/api/restaurants/{other.id}/menu", headers=headers).status_code == 404
        assert client.get(f"/api/restaurants/{closed.id}/menu", headers=headers).json()["dishes"] == []


def test_signup_login_profile_and_expiry(database):
    engine, client = database
    profile = {"diet": "veg", "allergens": ["tree nuts"], "city": "Pune", "budget": 200, "lat": 18.5, "lng": 73.8}
    credentials = {"email": "person@example.com", "password": "secret-password"}
    response = client.post("/api/auth/signup", json={**credentials, "profile": profile})
    assert response.status_code == 201, response.text
    duplicate = client.post("/api/auth/signup", json={**credentials, "profile": profile})
    assert duplicate.status_code == 409
    logged = client.post("/api/auth/login", json=credentials)
    assert logged.status_code == 200
    assert client.post("/api/auth/login", json={**credentials, "password": "incorrect"}).status_code == 401
    headers = {"Authorization": "Bearer " + logged.json()["token"]}
    assert client.put("/api/profile", headers=headers, json={**profile, "budget": 350}).status_code == 200
    assert client.get("/api/profile", headers=headers).json()["budget"] == 350
    with Session(engine) as db:
        user = db.scalar(select(User).where(User.email == credentials["email"]))
        assert user.password_hash.startswith("$argon2id$")
        stored = db.get(Token, digest(logged.json()["token"]))
        stored.expires_at = time.time() - 1
        db.commit()
    assert client.get("/api/profile", headers=headers).status_code == 401


def test_rate_limit(monkeypatch):
    monkeypatch.setenv("EVAL_RATE_LIMIT", "1")
    engine = make_engine("sqlite:///:memory:")
    with TestClient(create_app(engine)) as client:
        token(client)
        result = client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Pune", "budget": 200})
        assert result.status_code == 429
    engine.dispose()

def test_query_searches_dishes_and_tightens_restrictions(database):
    _, client = database
    headers = token(client, diet="veg", allergens=["peanuts"], budget=1000)
    result = client.get("/api/restaurants/search", headers=headers,
                        params={"query": "dosa", "diet": "nonveg", "exclude_allergens": "milk"})
    assert result.status_code == 200
    dishes = [dish for restaurant in result.json()["restaurants"] for dish in restaurant["dishes"]]
    assert dishes
    assert all("dosa" in dish["name"].lower() and dish["veg_type"] == "veg"
               and not {"peanut", "dairy"}.intersection(dish["allergens"]) for dish in dishes)
    assert client.get("/api/restaurants/search", headers=headers,
                      params={"exclude_allergens": "unknown"}).status_code == 422
