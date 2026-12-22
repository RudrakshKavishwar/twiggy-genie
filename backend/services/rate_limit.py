"""Database-backed fixed-window limits shared by all function instances."""
import os
import time

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from backend.app.errors import fail
from backend.app.models import RateLimit


def check_eval_limit(db: Session) -> None:
    now = time.time()
    window = int(now // 60)
    key = f"eval:{window}"
    insert = pg_insert if db.bind.dialect.name == "postgresql" else sqlite_insert
    statement = insert(RateLimit).values(key=key, count=1, expires_at=(window + 1) * 60)
    statement = statement.on_conflict_do_update(
        index_elements=["key"], set_={"count": RateLimit.count + 1}
    ).returning(RateLimit.count)
    count = db.scalar(statement)
    db.execute(delete(RateLimit).where(RateLimit.expires_at < now - 60))
    if count > int(os.getenv("EVAL_RATE_LIMIT", "60")):
        fail("RATE_LIMITED", "Too many eval requests.", "Wait one minute.", 429)
