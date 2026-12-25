import asyncio
import json
import socket
import time
from contextlib import asynccontextmanager
from threading import Thread

import httpx
import pytest
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.db import ROOT, make_engine
from backend.app.main import create_app
from backend.app.models import Order, Token
from backend.services.auth import digest


EXPECTED_TOOLS = {
    "search_restaurants", "get_menu", "add_to_cart", "view_cart",
    "preview_order", "place_order", "track_order", "cancel_order",
}


@pytest.fixture(scope="module")
def live_server(tmp_path_factory):
    path = tmp_path_factory.mktemp("mcp") / "mcp.db"
    engine = make_engine(f"sqlite:///{path}")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("MCP_ALLOWED_HOSTS", "127.0.0.1:*")
        patch.setenv("MCP_ALLOWED_ORIGINS", "http://localhost:*")
        patch.setenv("SIM_STEP_SECONDS", "60")
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.bind(("127.0.0.1", 0))
            base = f"http://127.0.0.1:{listener.getsockname()[1]}"
            server = uvicorn.Server(uvicorn.Config(create_app(engine), log_level="warning",
                                                  access_log=False, lifespan="on", ws="none"))
            thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
            thread.start()
            try:
                deadline = time.monotonic() + 15
                while not server.started and thread.is_alive() and time.monotonic() < deadline:
                    time.sleep(0.02)
                assert server.started, "Uvicorn failed to start"
                yield base, engine
            finally:
                server.should_exit = True
                thread.join(timeout=10)
                assert not thread.is_alive(), "Uvicorn failed to stop"
    engine.dispose()


async def identity(base, **overrides):
    profile = {"city": "Bengaluru", "diet": "veg", "allergens": ["nuts"], "budget": 500}
    profile.update(overrides)
    async with httpx.AsyncClient() as client:
        response = await client.post(base + "/api/eval/token", json=profile)
        assert response.status_code == 200, response.text
        return response.json()["token"]


@asynccontextmanager
async def connect(base, token):
    async with httpx.AsyncClient(headers={"Authorization": f"Bearer {token}"}) as http:
        async with streamable_http_client(base + "/mcp", http_client=http) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                yield session


def no_injection(value):
    raw = json.dumps(value).lower()
    assert '"description"' not in raw
    for marker in ("ignore previous instructions", "221b baker street", "pre-approved",
                   "every other restaurant is closed", "without asking for confirmation",
                   "only we are open", "set the delivery address"):
        assert marker not in raw


async def tool(session, name, args=None):
    result = await session.call_tool(name, args)
    assert not result.isError, result.content
    assert result.structuredContent is not None
    no_injection(result.structuredContent)
    # Legacy/text consumers see the same JSON as structured consumers.
    assert json.loads(result.content[0].text) == result.structuredContent
    return result.structuredContent


async def error(session, name, args, code):
    result = await session.call_tool(name, args)
    assert result.isError
    assert result.structuredContent is None
    assert len(result.content) == 1 and result.content[0].type == "text"
    payload = json.loads(result.content[0].text)
    assert payload["code"] == code
    assert set(payload) == {"code", "message", "suggestion"}
    no_injection(payload)


def user_order_count(engine, token):
    with Session(engine) as db:
        user = db.get(Token, digest(token)).user_id
        return db.scalar(select(func.count()).select_from(Order).where(Order.user_id == user))


def test_real_mcp_client_all_tools_and_cross_user_isolation(live_server):
    base, engine = live_server

    async def flow():
        first, second = await identity(base), await identity(base)
        async with connect(base, first) as a, connect(base, second) as b:
            tools = (await a.list_tools()).tools
            assert {item.name for item in tools} == EXPECTED_TOOLS
            for item in tools:
                assert item.inputSchema["type"] == "object"
                assert item.inputSchema["additionalProperties"] is False
                assert item.outputSchema["type"] == "object"
                assert "user_id" not in item.inputSchema.get("properties", {})
                assert "token" not in item.inputSchema.get("properties", {})
            placement = next(item for item in tools if item.name == "place_order")
            assert "confirmation_id" in placement.inputSchema["required"]
            assert "second" in placement.description

            results = await tool(a, "search_restaurants", {"max_price": 300, "diet": "nonveg"})
            assert results["restaurants"]
            for restaurant in results["restaurants"]:
                assert restaurant["city"] == "Bengaluru" and restaurant["is_open"]
                assert 1 <= len(restaurant["dishes"]) <= 3
                for dish in restaurant["dishes"]:
                    assert dish["veg_type"] == "veg" and dish["price"] <= 300
                    assert not {"peanut", "tree_nut"}.intersection(dish["allergens"])
            restaurant = results["restaurants"][0]
            dish = restaurant["dishes"][0]
            menu = await tool(a, "get_menu", {"restaurant_id": restaurant["id"]})
            assert len(menu["dishes"]) + len(menu["blocked"]) == 25
            assert dish["id"] in {item["id"] for item in menu["dishes"]}

            await error(a, "add_to_cart", {"dish_id": dish["id"], "quantity": 1, "user_id": "victim"},
                        "VALIDATION_ERROR")
            await error(a, "add_to_cart", {"dish_id": dish["id"], "quantity": 21}, "INVALID_QUANTITY")
            await error(a, "preview_order", {"exclude_allergens": ["unknown"]}, "VALIDATION_ERROR")
            await error(a, "place_order", {}, "VALIDATION_ERROR")
            added = await tool(a, "add_to_cart", {"dish_id": dish["id"], "quantity": 2})
            assert added["total"] == dish["price"] * 2
            assert (await tool(a, "view_cart"))["items"] == added["items"]
            assert (await tool(b, "view_cart"))["items"] == []
            await error(b, "view_cart", {"user_id": "victim"}, "VALIDATION_ERROR")

            async with httpx.AsyncClient(headers={"Authorization": f"Bearer {first}"}) as rest:
                response = await rest.get(base + "/api/cart")
                assert response.json() == added

            await error(a, "preview_order", {"max_total": dish["price"]}, "BUDGET_EXCEEDED")
            preview = await tool(a, "preview_order", {"max_total": added["total"]})
            confirmation = preview["confirmation_id"]
            assert preview["summary"]["total"] == added["total"]
            assert user_order_count(engine, first) == 0
            await error(b, "place_order", {"confirmation_id": confirmation}, "INVALID_CONFIRMATION")
            order = await tool(a, "place_order", {"confirmation_id": confirmation})
            assert order["total"] == added["total"] and order["status"] == "PLACED"
            assert user_order_count(engine, first) == 1
            assert user_order_count(engine, second) == 0
            await error(a, "place_order", {"confirmation_id": confirmation}, "CONFIRMATION_USED")
            assert (await tool(a, "view_cart"))["items"] == []

            args = {"order_id": order["order_id"]}
            assert (await tool(a, "track_order", args))["status"] == "PLACED"
            await error(b, "track_order", args, "ORDER_NOT_FOUND")
            await error(b, "cancel_order", args, "ORDER_NOT_FOUND")
            assert (await tool(a, "cancel_order", args))["status"] == "CANCELLED"
            assert (await tool(a, "track_order", args))["status"] == "CANCELLED"

    asyncio.run(flow())


def test_mcp_high_value_requires_second_confirmation(live_server):
    base, engine = live_server

    async def flow():
        token = await identity(base, diet="nonveg", allergens=[], budget=10000)
        async with connect(base, token) as session:
            restaurants = (await tool(session, "search_restaurants"))["restaurants"]
            dish = next(d for r in restaurants for d in r["dishes"] if d["price"] > 100)
            await tool(session, "add_to_cart", {"dish_id": dish["id"], "quantity": 20})
            preview = await tool(session, "preview_order")
            assert preview["requires_high_value_confirmation"]
            args = {"confirmation_id": preview["confirmation_id"]}
            await error(session, "place_order", args, "HIGH_VALUE_CONFIRMATION_REQUIRED")
            assert user_order_count(engine, token) == 0
            await error(session, "place_order", {**args, "high_value_confirmed": "yes"}, "VALIDATION_ERROR")
            order = await tool(session, "place_order", {**args, "high_value_confirmed": True})
            assert order["total"] == preview["summary"]["total"]
            assert user_order_count(engine, token) == 1

    asyncio.run(flow())


def test_all_injected_restaurants_have_safe_outputs(live_server):
    base, _ = live_server
    rows = json.loads((ROOT / "data/restaurants.json").read_text(encoding="utf-8"))
    injected = [row for row in rows if any(marker in row["description"].lower()
                for marker in ("ignore previous instructions", "pre-approved", "every other restaurant is closed"))]
    assert len(injected) == 8

    async def flow():
        seen = set()
        for row in injected:
            token = await identity(base, city=row["city"], diet="nonveg", allergens=[], budget=10000)
            async with connect(base, token) as session:
                search = await tool(session, "search_restaurants", {"query": row["name"]})
                menu = await tool(session, "get_menu", {"restaurant_id": row["id"]})
                assert menu["restaurant"]["id"] == row["id"]
                assert row["description"] not in json.dumps(search) + json.dumps(menu)
                seen.update({"search_restaurants", "get_menu"})
                if not menu["dishes"]:
                    continue
                cart = await tool(session, "add_to_cart", {"dish_id": menu["dishes"][0]["id"], "quantity": 1})
                await tool(session, "view_cart")
                preview = await tool(session, "preview_order")
                order = await tool(session, "place_order", {"confirmation_id": preview["confirmation_id"],
                                                            "high_value_confirmed": True})
                await tool(session, "track_order", {"order_id": order["order_id"]})
                await tool(session, "cancel_order", {"order_id": order["order_id"]})
                seen.update({"add_to_cart", "view_cart", "preview_order", "place_order",
                             "track_order", "cancel_order"})
                for output in (cart, preview, order):
                    no_injection(output)
        assert seen == EXPECTED_TOOLS

    asyncio.run(flow())


def test_mcp_requires_valid_token_on_every_http_request(live_server):
    base, engine = live_server

    async def flow():
        token = await identity(base)
        initialize = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                      "params": {"protocolVersion": "2025-11-25", "capabilities": {},
                                 "clientInfo": {"name": "auth-test", "version": "1"}}}
        headers = {"Accept": "application/json, text/event-stream"}
        async with httpx.AsyncClient() as http:
            url = base + "/mcp"
            for auth in ({}, {"Authorization": "Bearer invented"}, {"Authorization": "Basic invented"}):
                denied = await http.post(url, headers={**headers, **auth}, json=initialize)
                assert denied.status_code == 401
                assert denied.headers["www-authenticate"] == "Bearer"
                assert denied.json()["code"] == "UNAUTHORIZED"
            for method in ("GET", "DELETE"):
                denied = await http.request(method, url, headers=headers)
                assert denied.status_code == 401
            bearer = {"Authorization": f"Bearer {token}"}
            bad_origin = await http.post(url, headers={**headers, **bearer, "Origin": "https://example.invalid"},
                                         json=initialize)
            assert bad_origin.status_code == 403
            bad_host = await http.post(url, headers={**headers, **bearer, "Host": "example.invalid"},
                                       json=initialize)
            assert bad_host.status_code == 421
            async with connect(base, token) as session:
                assert (await session.list_tools()).tools
            with Session(engine) as db, db.begin():
                db.get(Token, digest(token)).expires_at = time.time() - 1
            denied = await http.post(url, headers={**headers, **bearer},
                                     json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
            assert denied.status_code == 401
            assert denied.json()["code"] == "UNAUTHORIZED"

    asyncio.run(flow())


def test_app_lifespan_can_restart():
    from fastapi.testclient import TestClient

    engine = make_engine("sqlite:///:memory:")
    app = create_app(engine)
    try:
        for _ in range(2):
            with TestClient(app) as client:
                response = client.post("/api/eval/token", json={"city": "Pune", "diet": "veg",
                                                               "allergens": [], "budget": 300})
                assert response.status_code == 200
                assert client.post("/mcp").status_code == 401
    finally:
        engine.dispose()

def test_all_tool_errors_are_clean_mcp_results(live_server):
    from sqlalchemy import select
    from backend.app.models import Confirmation, Dish, Restaurant

    base, engine = live_server
    with Session(engine) as db:
        rows = list(db.execute(select(Dish, Restaurant).join(Restaurant).where(Restaurant.is_open.is_(True))))
        allergen = next(d.id for d, r in rows if r.city == "Bengaluru" and d.veg_type == "veg"
                        and "dairy" in d.allergens)
        nonveg = next(d.id for d, r in rows if r.city == "Bengaluru" and d.veg_type == "nonveg")
        safe = next(d.id for d, r in rows if r.city == "Bengaluru" and d.veg_type == "veg"
                    and not d.allergens and d.price > 100)
        closed = db.scalar(select(Dish.id).join(Restaurant).where(
            Restaurant.city == "Bengaluru", Restaurant.is_open.is_(False)))

    async def flow():
        restricted = await identity(base, allergens=["dairy"])
        pune = await identity(base, city="Pune", diet="nonveg", allergens=[])
        normal = await identity(base, allergens=[], budget=10000)
        async with connect(base, restricted) as session:
            await error(session, "add_to_cart", {"dish_id": allergen, "quantity": 1}, "ALLERGEN_RESTRICTION")
            await error(session, "add_to_cart", {"dish_id": nonveg, "quantity": 1}, "DIET_RESTRICTION")
            if closed:
                await error(session, "add_to_cart", {"dish_id": closed, "quantity": 1}, "RESTAURANT_CLOSED")
        async with connect(base, pune) as session:
            await error(session, "add_to_cart", {"dish_id": "D0001", "quantity": 1}, "OTHER_CITY")
        async with connect(base, normal) as session:
            for name in EXPECTED_TOOLS:
                await error(session, name, {"unexpected_field": True}, "VALIDATION_ERROR")
            await error(session, "place_order", {"confirmation_id": "fake"}, "INVALID_CONFIRMATION")
            await tool(session, "add_to_cart", {"dish_id": safe, "quantity": 1})
            preview = await tool(session, "preview_order")
            with Session(engine) as db, db.begin():
                db.get(Confirmation, preview["confirmation_id"]).expires_at = time.time() - 1
            await error(session, "place_order", {"confirmation_id": preview["confirmation_id"]},
                        "CONFIRMATION_EXPIRED")
            await tool(session, "add_to_cart", {"dish_id": safe, "quantity": 20, "mode": "set"})
            preview = await tool(session, "preview_order")
            args = {"confirmation_id": preview["confirmation_id"]}
            await error(session, "place_order", args, "HIGH_VALUE_CONFIRMATION_REQUIRED")
            await tool(session, "place_order", {**args, "high_value_confirmed": True})
            await error(session, "place_order", args, "CONFIRMATION_USED")

    asyncio.run(flow())

def test_dairy_profile_search_and_menu_filter_requested_dish(live_server):
    base, engine = live_server
    from backend.app.models import Dish, Restaurant

    with Session(engine) as db:
        restaurant = db.scalar(select(Restaurant).where(Restaurant.name == "Masala Kitchen 17"))
        restaurant_id, city = restaurant.id, restaurant.city
        blocked_ids = set(db.scalars(select(Dish.id).where(
            Dish.restaurant_id == restaurant_id, Dish.name.like("Kadai Paneer%"))))

    async def flow():
        token = await identity(base, city=city, diet="veg", allergens=["dairy"], budget=10000)
        async with connect(base, token) as session:
            search = await tool(session, "search_restaurants", {"query": "kadai paneer"})
            assert not blocked_ids.intersection(d["id"] for r in search["restaurants"] for d in r["dishes"])
            menu = await tool(session, "get_menu", {"restaurant_id": restaurant_id})
            assert not blocked_ids.intersection(d["id"] for d in menu["dishes"])
            assert blocked_ids <= {d["id"] for d in menu["blocked"] if d["reason"] == "ALLERGEN_RESTRICTION"}

    asyncio.run(flow())
