import hashlib
import os
import secrets
import time
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.models import Profile, Restaurant, Token, User
from backend.app.schemas import EvalProfile, ProfileInput
from backend.services.catalog import fail

hasher = PasswordHasher()


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_token(db: Session, user_id: str) -> str:
    value = secrets.token_urlsafe(32)
    db.add(Token(digest=digest(value), user_id=user_id,
                 expires_at=time.time() + int(os.getenv("TOKEN_TTL_SECONDS", "86400"))))
    return value


def authenticate(db: Session, value: str) -> Profile:
    token = db.get(Token, digest(value))
    if token is None or token.expires_at <= time.time():
        fail("UNAUTHORIZED", "Invalid or expired token.", "Sign in again.", 401)
    profile = db.get(Profile, token.user_id)
    if profile is None:
        fail("UNAUTHORIZED", "Profile unavailable.", "Sign in again.", 401)
    return profile


def create_user(db: Session, email: str, password_hash: str | None, profile: ProfileInput) -> str:
    user = User(id=str(uuid4()), email=email, password_hash=password_hash)
    db.add(user)
    db.flush()
    db.add(Profile(user_id=user.id, **profile.model_dump()))
    return issue_token(db, user.id)


def eval_user(db: Session, profile: EvalProfile) -> str:
    lat, lng = db.execute(select(func.avg(Restaurant.lat), func.avg(Restaurant.lng))
                          .where(Restaurant.city == profile.city)).one()
    return create_user(db, f"{uuid4()}@eval.invalid", None,
                       ProfileInput(**profile.model_dump(), lat=lat, lng=lng))


def login(db: Session, email: str, password: str) -> str:
    user = db.scalar(select(User).where(User.email == email))
    if user and user.password_hash:
        try:
            if hasher.verify(user.password_hash, password):
                return issue_token(db, user.id)
        except VerifyMismatchError:
            pass
    fail("INVALID_CREDENTIALS", "Incorrect email or password.", "Check your credentials.", 401)
