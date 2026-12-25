from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models import Dish, Restaurant, WeatherCache
from backend.policy import dish_block
from backend.services.suggestions import TTL, time_bucket, weather
from backend.tests.test_phase2 import database, identity, owner
from backend.app.models import Profile


@pytest.mark.parametrize("hour,period", [(0, "late night"), (5, "breakfast"), (10, "breakfast"),
    (11, "lunch"), (15, "snack"), (18, "dinner"), (23, "late night")])
def test_time_buckets(hour, period):
    assert time_bucket(hour) == period


def test_suggestions_policy_cache_and_fallback(database, monkeypatch):
    engine, client = database
    headers = identity(client, diet="veg", allergens=["dairy"], budget=300)
    calls = []

    def forecast(*args, **kwargs):
        calls.append(kwargs)
        return httpx.Response(200, json={"current": {"weather_code": 61, "temperature_2m": 23}},
                              request=httpx.Request("GET", args[0]))

    monkeypatch.setattr(httpx, "get", forecast)
    with Session(engine) as db:
        db.query(WeatherCache).delete()
        db.commit()
    response = client.get("/api/suggestions", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["weather"] == "Rainy" and data["suggestions"]
    assert client.get("/api/suggestions", headers=headers).status_code == 200
    assert len(calls) == 1
    assert "description" not in str(data).lower()
    with Session(engine) as db:
        profile = db.get(Profile, owner(db, headers))
        for item in data["suggestions"]:
            dish = db.get(Dish, item["dish"]["id"])
            restaurant = db.get(Restaurant, item["restaurant_id"])
            assert not dish_block(profile, restaurant, dish) and dish.price <= profile.budget
        cached = db.get(WeatherCache, profile.city)
        cached.fetched_at -= TTL + 1
        db.commit()

    def unavailable(*args, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(httpx, "get", unavailable)
    fallback = client.get("/api/suggestions", headers=headers).json()
    assert fallback["weather"] is None and fallback["suggestions"]
    assert all(fallback["period"] in row["reason"].lower() for row in fallback["suggestions"])
