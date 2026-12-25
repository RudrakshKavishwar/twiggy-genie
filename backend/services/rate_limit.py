"""Database-backed fixed-window limits shared by all function instances."""
import os
import time
import hashlib

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from backend.app.errors import fail
from backend.app.models import RateLimit


def check_otp_limit(db: Session, action: str, phone: str | None, ip: str) -> None:
    """Persist attempts even when a subsequent authentication check fails."""
    now = time.time()
    window_seconds = 900
    window = int(now // window_seconds)
    limits = [("ip", ip, 30 if action == "send" else 100)]
    if phone:
        limits.append(("phone", phone, 5 if action == "send" else 20))
    insert = pg_insert if db.bind.dialect.name == "postgresql" else sqlite_insert
    exceeded = False
    for kind, value, maximum in limits:
        identity = hashlib.sha256(value.encode()).hexdigest()
        key = f"otp:{action}:{kind}:{window}:{identity}"
        statement = insert(RateLimit).values(key=key, count=1, expires_at=(window + 1) * window_seconds)
        statement = statement.on_conflict_do_update(
            index_elements=["key"], set_={"count": RateLimit.count + 1}
        ).returning(RateLimit.count)
        exceeded |= db.scalar(statement) > maximum
    db.execute(delete(RateLimit).where(RateLimit.expires_at < now - 60))
    db.commit()
    if exceeded:
        fail("RATE_LIMITED", "Too many OTP requests or attempts.", "Wait 15 minutes before retrying.", 429)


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
