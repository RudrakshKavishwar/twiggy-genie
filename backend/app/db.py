import json
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, event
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
                db.merge(model(**row))
            db.flush()


engine = make_engine(os.getenv("DATABASE_URL", "sqlite:///./twiggy.db"))

if __name__ == "__main__":
    initialize(engine)
