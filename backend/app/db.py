import json
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, event
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend.app.models import Base, Dish, Restaurant

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def make_engine(url: str):
    if url.startswith(("postgres://", "postgresql://")):
        url = "postgresql+psycopg://" + url.split("://", 1)[1]
    options = {}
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


engine = make_engine(os.getenv("DATABASE_URL", "sqlite:///./twiggy.db"))

if __name__ == "__main__":
    initialize(engine)
