import json
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool, StaticPool

from backend.app.models import Base, Dish, Restaurant

ROOT = Path(__file__).resolve().parents[2]
if not os.getenv("VERCEL"):
    load_dotenv(ROOT / ".env")


def make_engine(url: str):
    if url.startswith(("postgres://", "postgresql://")):
        url = "postgresql+psycopg://" + url.split("://", 1)[1]
    options = {"poolclass": NullPool} if url.startswith("postgresql") else {}
    if url.startswith("sqlite"):
        options["connect_args"] = {"check_same_thread": False}
        if url.endswith(":memory:"):
            options["poolclass"] = StaticPool
    engine = create_engine(url, **options)
    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def enable_foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")
    return engine


def initialize(engine) -> None:
    Base.metadata.create_all(engine)
    # ``create_all`` intentionally does not mutate an existing assessment DB.
    # These tiny additive migrations keep a Phase 1/2 PostgreSQL database
    # usable when the phone auth flow is introduced.
    if engine.dialect.name in {"postgresql", "sqlite"}:
        with engine.begin() as connection:
            columns = {column["name"] for column in inspect(connection).get_columns("users")}
            statements = {
                "phone": "ALTER TABLE users ADD COLUMN phone VARCHAR(10)",
                "name": "ALTER TABLE users ADD COLUMN name VARCHAR(120)",
                "pin_hash": "ALTER TABLE users ADD COLUMN pin_hash VARCHAR",
                "pin_failed_attempts": "ALTER TABLE users ADD COLUMN pin_failed_attempts INTEGER NOT NULL DEFAULT 0",
                "pin_locked_until": "ALTER TABLE users ADD COLUMN pin_locked_until DOUBLE PRECISION",
            }
            for column, statement in statements.items():
                if column not in columns:
                    connection.execute(text(statement))
            if engine.dialect.name == "postgresql":
                connection.execute(text("ALTER TABLE users ALTER COLUMN email DROP NOT NULL"))
            connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_phone ON users (phone)"))
    with Session(engine) as db, db.begin():
        for filename, model in (("restaurants.json", Restaurant), ("dishes.json", Dish)):
            rows = json.loads((ROOT / "data" / filename).read_text(encoding="utf-8"))
            for row in rows:
                row.pop("description", None)
            insert = postgres_insert if engine.dialect.name == "postgresql" else sqlite_insert
            # Batch upserts keep seeding repeatable without thousands of network round trips.
            for offset in range(0, len(rows), 200):
                statement = insert(model).values(rows[offset:offset + 200])
                updates = {column.name: statement.excluded[column.name]
                           for column in model.__table__.columns if column.name != "id"}
                db.execute(statement.on_conflict_do_update(index_elements=["id"], set_=updates))


def configured_url() -> str:
    url = os.getenv("DATABASE_URL")
    if os.getenv("VERCEL") and (not url or not url.startswith(("postgres://", "postgresql://", "postgresql+psycopg://"))):
        raise RuntimeError("A PostgreSQL DATABASE_URL is required on Vercel.")
    return url or "sqlite:///./twiggy.db"


engine = make_engine(configured_url())

if __name__ == "__main__":
    initialize(engine)
