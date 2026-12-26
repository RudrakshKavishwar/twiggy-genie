"""Exercise the Vercel-style app without ASGI lifespan or a listening backend."""
import json

from fastapi.testclient import TestClient

from backend.app.db import initialize, make_engine
from backend.app.main import create_app
from backend.tests.test_agent import FakeModel, order_count


def test_health_reports_public_deployment_revision(tmp_path, monkeypatch):
    revision = "a" * 40
    monkeypatch.setenv("VERCEL_GIT_COMMIT_SHA", revision)
    engine = make_engine(f"sqlite:///{tmp_path / 'health.db'}")
    initialize(engine)
    try:
        with TestClient(create_app(engine, model_factory=FakeModel, serverless=True)) as client:
            assert client.get("/health").json()["revision"] == revision
            monkeypatch.setenv("VERCEL_GIT_COMMIT_SHA", "invalid")
            assert client.get("/health").json()["revision"] is None
    finally:
        engine.dispose()


def test_serverless_upgrades_missing_bonus_tables(tmp_path):
    from sqlalchemy import inspect, text
    from backend.app.db import ensure_bonus_schema

    engine = make_engine(f"sqlite:///{tmp_path / 'migration.db'}")
    initialize(engine)
    with engine.begin() as connection:
        for name in ("group_items", "group_participants", "group_carts", "weather_cache"):
            connection.execute(text(f"DROP TABLE {name}"))
    app = create_app(engine, model_factory=FakeModel, serverless=True)
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/api/groups").status_code == 401
        response = client.post("/api/eval/token", json={
            "diet": "veg", "allergens": [], "city": "Pune", "budget": 500})
        token = response.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}
        dishes = client.get("/api/restaurants/search", headers=headers).json()["restaurants"][0]["dishes"]
        assert client.post("/api/cart/items", headers=headers,
                           json={"dish_id": dishes[0]["id"], "quantity": 1}).status_code == 200
        assert client.post("/api/orders/preview", headers=headers, json={}).status_code == 200
        assert client.get("/api/groups", headers=headers).status_code == 200
    ensure_bonus_schema(engine)
    assert {"weather_cache", "group_carts", "group_participants", "group_items"} <= set(inspect(engine).get_table_names())
    engine.dispose()


def test_bonus_schema_adds_missing_columns_without_dropping_rows(tmp_path):
    from sqlalchemy import inspect, text
    from backend.app.db import ensure_bonus_schema

    engine = make_engine(f"sqlite:///{tmp_path / 'old-schema.db'}")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE group_carts (id VARCHAR(36) PRIMARY KEY)"))
        connection.execute(text("INSERT INTO group_carts (id) VALUES ('existing')"))
        connection.execute(text("CREATE TABLE confirmations (id TEXT PRIMARY KEY, expires_at FLOAT NOT NULL)"))
        connection.execute(text("INSERT INTO confirmations VALUES ('old', 9999999999)"))
    ensure_bonus_schema(engine)
    assert {"max_total", "constraints"} <= {c["name"] for c in inspect(engine).get_columns("group_carts")}
    with engine.connect() as connection:
        assert connection.execute(text("SELECT id FROM group_carts")).scalar() == "existing"
        assert connection.execute(text("SELECT expires_at FROM confirmations")).scalar() == 0
    engine.dispose()


def test_serverless_stream_confirmation_and_shared_limit(tmp_path, monkeypatch):
    engine = make_engine(f"sqlite:///{tmp_path / 'serverless.db'}")
    initialize(engine)
    monkeypatch.setenv("EVAL_RATE_LIMIT", "2")
    monkeypatch.setenv("MCP_ALLOWED_HOSTS", "127.0.0.1,testserver")
    monkeypatch.delenv("MCP_URL", raising=False)
    apps = [create_app(engine, model_factory=FakeModel, serverless=True) for _ in range(2)]
    clients = [TestClient(app) for app in apps]
    try:
        assert clients[0].get("/health").status_code == 200
        body = {"city": "Bengaluru", "diet": "veg", "allergens": [], "budget": 10000}
        token = clients[0].post("/api/eval/token", json=body).json()["token"]
        assert clients[1].post("/api/eval/token", json=body).status_code == 200
        assert clients[0].post("/api/eval/token", json=body).status_code == 429
        headers = {"Authorization": f"Bearer {token}"}

        def turn(client, message, session_id=None):
            response = client.post("/api/chat", headers=headers,
                                   json={"message": message, "session_id": session_id})
            assert response.status_code == 200
            assert response.headers["content-type"].startswith("text/event-stream")
            return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]

        events = turn(clients[0], "Order dosa")
        assert events[-1]["type"] == "done"
        assert events[-1]["pending_confirmation"]
        assert any(event["type"] == "tool_result" and event["ok"] for event in events)
        assert order_count(engine, token) == 0
        events = turn(clients[1], "yes", events[0]["session_id"])
        assert events[-1]["type"] == "done"
        assert order_count(engine, token) == 1
    finally:
        for client in clients:
            client.close()
        engine.dispose()

def test_vercel_entrypoint_import_from_backend_root():
    import os
    import subprocess
    import sys
    from pathlib import Path

    env = os.environ.copy()
    env.update(VERCEL="1", DATABASE_URL="postgresql://localhost/test")
    result = subprocess.run(
        [sys.executable, "-c", "from main import app; assert app.title == 'Twiggy Genie'"],
        cwd=Path(__file__).resolve().parents[1], env=env, capture_output=True
    )
    assert result.returncode == 0


def test_serverless_sse_arrives_before_model_finishes(tmp_path):
    import asyncio
    import socket
    import time
    from threading import Event, Thread

    import httpx
    import uvicorn
    from langchain_core.messages import AIMessage

    release = Event()

    class SlowModel(FakeModel):
        async def ainvoke(self, messages):
            while not release.is_set():
                await asyncio.sleep(0.01)
            return AIMessage(content="Here are your options.")

    engine = make_engine(f"sqlite:///{tmp_path / 'stream.db'}")
    initialize(engine)
    app = create_app(engine, model_factory=SlowModel, serverless=True)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        base = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(app, log_level="critical", access_log=False, ws="none"))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started and time.monotonic() < deadline:
                time.sleep(0.02)
            assert server.started
            with httpx.Client(timeout=10) as client:
                token = client.post(base + "/api/eval/token", json={
                    "city": "Bengaluru", "diet": "veg", "allergens": [], "budget": 500
                }).json()["token"]
                with client.stream("POST", base + "/api/chat", headers={"Authorization": f"Bearer {token}"},
                                   json={"message": "Find dosa"}) as response:
                    lines = response.iter_lines()
                    assert next(lines) == "event: session"
                    assert not release.is_set()
                    release.set()
                    remaining = list(lines)
                    assert "event: done" in remaining
        finally:
            release.set()
            server.should_exit = True
            thread.join(timeout=10)
            engine.dispose()
