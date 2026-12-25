import hashlib
import importlib
import os
import secrets
import time
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from backend.app.models import OTPChallenge, Profile, Restaurant, Token, User
from backend.app.schemas import EvalProfile, ProfileInput, normalize_phone
from backend.app.errors import fail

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


def _otp_secret(challenge_id: str, otp: str) -> str:
    return f"{challenge_id}:{otp}"


def deliver_otp(phone: str, value: str) -> None:
    """Load a configured sender callable. Never silently discard a production OTP."""
    module = os.getenv("OTP_SENDER_MODULE", "").strip()
    try:
        sender = getattr(importlib.import_module(module), "send_otp") if module else None
        if not callable(sender):
            raise RuntimeError("Sender not configured")
        sender(phone, value)
    except Exception:
        fail("OTP_SENDER_UNAVAILABLE", "OTP delivery is unavailable.", "Try again later.", 503)


def request_otp(db: Session, phone: str, purpose: str) -> dict:
    """Create or refresh a challenge. The sender is deliberately replaceable.

    DEMO_OTP returns the code in the response for local development; a real
    sender can consume the returned code in ``send_otp`` without changing the
    auth contract.
    """
    phone = normalize_phone(phone)
    if db.bind.dialect.name == "postgresql":
        # Serialize requests for the same phone across function instances.
        lock_id = int.from_bytes(hashlib.sha256(phone.encode()).digest()[:8], "big", signed=True)
        db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": lock_id})
    now = time.time()
    cooldown = int(os.getenv("OTP_RESEND_COOLDOWN_SECONDS", "30"))
    challenge = db.scalar(select(OTPChallenge).where(
        OTPChallenge.phone == phone, OTPChallenge.purpose == purpose,
        OTPChallenge.consumed_at.is_(None)).order_by(OTPChallenge.created_at.desc()))
    if challenge and now - challenge.last_sent_at < cooldown:
        fail("OTP_RESEND_COOLDOWN", "Please wait before requesting another OTP.",
             f"Retry in {max(1, int(cooldown - (now - challenge.last_sent_at)))} seconds.", 429)
    value = f"{secrets.randbelow(1_000_000):06d}"
    if challenge is None:
        challenge = OTPChallenge(id=secrets.token_urlsafe(32), phone=phone, purpose=purpose,
                                 created_at=now, last_sent_at=now, expires_at=now + 300,
                                 attempts=0, otp_hash="")
        db.add(challenge)
    else:
        challenge.last_sent_at = now
        challenge.expires_at = now + 300
        challenge.attempts = 0
        challenge.verified_at = None
    challenge.otp_hash = hasher.hash(_otp_secret(challenge.id, value))
    demo = os.getenv("OTP_MODE", "").strip().lower() == "demo"
    if not demo:
        deliver_otp(phone, value)
    result = {"challenge_id": challenge.id, "expires_at": challenge.expires_at, "demo": demo}
    if demo:
        result["demo_otp"] = value
    return result


def verify_otp(db: Session, challenge_id: str, otp: str) -> OTPChallenge:
    challenge = db.scalar(select(OTPChallenge).where(OTPChallenge.id == challenge_id).with_for_update())
    now = time.time()
    if challenge is None or challenge.consumed_at is not None:
        fail("OTP_INVALID", "That OTP challenge is not valid.", "Request a new OTP.", 401)
    if challenge.expires_at <= now:
        fail("OTP_EXPIRED", "That OTP has expired.", "Request a new OTP.", 401)
    if challenge.attempts >= 5:
        fail("OTP_ATTEMPTS_EXCEEDED", "Too many incorrect OTP attempts.", "Request a new OTP.", 429)
    try:
        valid = hasher.verify(challenge.otp_hash, _otp_secret(challenge.id, otp))
    except (VerifyMismatchError, InvalidHashError):
        valid = False
    if not valid:
        challenge.attempts += 1
        # The route rolls back when ``fail`` raises, so persist the counter
        # before returning the structured authentication error.
        db.commit()
        fail("OTP_INVALID", "Incorrect OTP.", f"{max(0, 5 - challenge.attempts)} attempts remaining.", 401)
    challenge.verified_at = now
    return challenge


def _verified_challenge(db: Session, challenge_id: str, phone: str, purpose: str) -> OTPChallenge:
    challenge = db.scalar(select(OTPChallenge).where(OTPChallenge.id == challenge_id).with_for_update())
    if challenge is None or challenge.phone != phone or challenge.purpose != purpose or challenge.verified_at is None:
        fail("OTP_REQUIRED", "Verify the OTP before continuing.", "Request and verify a fresh OTP.", 401)
    if challenge.expires_at <= time.time() or challenge.consumed_at is not None:
        fail("OTP_EXPIRED", "That OTP verification has expired.", "Request a new OTP.", 401)
    return challenge


def create_phone_user(db: Session, phone: str, name: str, pin: str | None,
                      profile: ProfileInput, challenge_id: str) -> str:
    phone = normalize_phone(phone)
    challenge = _verified_challenge(db, challenge_id, phone, "signup")
    if db.scalar(select(User).where(User.phone == phone)):
        fail("PHONE_EXISTS", "That phone number is already registered.", "Log in instead.", 409)
    # The synthetic email keeps a pre-phone SQLite database (whose old column
    # was NOT NULL) compatible while email remains completely unused by the web flow.
    user = User(id=str(uuid4()), phone=phone, name=name.strip(), pin_hash=hasher.hash(pin) if pin else None,
                pin_failed_attempts=0, email=f"{phone}@phone.invalid", password_hash=None)
    db.add(user)
    db.flush()
    db.add(Profile(user_id=user.id, **profile.model_dump()))
    challenge.consumed_at = time.time()
    return issue_token(db, user.id)


def phone_login(db: Session, phone: str, pin: str, challenge_id: str) -> str:
    phone = normalize_phone(phone)
    challenge = _verified_challenge(db, challenge_id, phone, "login")
    user = db.scalar(select(User).where(User.phone == phone).with_for_update())
    if user is None:
        fail("INVALID_CREDENTIALS", "Phone number or PIN is incorrect.", "Check your details.", 401)
    if not user.pin_hash:
        fail("PIN_SETUP_REQUIRED", "Set a PIN for this account.", "Choose a six-digit PIN.", 409)
    if user.pin_locked_until and user.pin_locked_until > time.time():
        fail("PIN_LOCKED", "PIN is temporarily locked after too many attempts.",
             "Try again later or contact support.", 423)
    if user.pin_locked_until:
        user.pin_failed_attempts = 0
        user.pin_locked_until = None
    try:
        valid = hasher.verify(user.pin_hash, pin)
    except VerifyMismatchError:
        valid = False
    if not valid:
        user.pin_failed_attempts += 1
        if user.pin_failed_attempts >= 5:
            user.pin_locked_until = time.time() + 900
        db.commit()
        fail("INVALID_PIN", "Incorrect PIN.", "Check your 6-digit PIN.", 401)
    user.pin_failed_attempts = 0
    user.pin_locked_until = None
    challenge.consumed_at = time.time()
    return issue_token(db, user.id)


def phone_otp_login(db: Session, phone: str, challenge_id: str) -> str:
    _verified_challenge(db, challenge_id, normalize_phone(phone), "login")
    fail("PIN_REQUIRED", "A PIN is required to log in.", "Use the PIN login endpoint.", 401)


def setup_legacy_pin(db: Session, phone: str, challenge_id: str, pin: str) -> str:
    """Migrate a verified phone account that predates PINs. Never replace an existing PIN."""
    phone = normalize_phone(phone)
    challenge = _verified_challenge(db, challenge_id, phone, "login")
    user = db.scalar(select(User).where(User.phone == phone).with_for_update())
    if user is None or user.pin_hash:
        fail("PIN_SETUP_UNAVAILABLE", "PIN setup is unavailable.", "Log in with your PIN.", 409)
    user.pin_hash = hasher.hash(pin)
    user.pin_failed_attempts = 0
    user.pin_locked_until = None
    challenge.consumed_at = time.time()
    return issue_token(db, user.id)


def reset_pin(db: Session, phone: str, challenge_id: str, pin: str) -> None:
    phone = normalize_phone(phone)
    challenge = _verified_challenge(db, challenge_id, phone, "reset_pin")
    user = db.scalar(select(User).where(User.phone == phone).with_for_update())
    if user is None:
        fail("PIN_RESET_UNAVAILABLE", "PIN reset is unavailable.", "Check your number.", 401)
    user.pin_hash = hasher.hash(pin)
    user.pin_failed_attempts = 0
    user.pin_locked_until = None
    challenge.consumed_at = time.time()
    for token in db.scalars(select(Token).where(Token.user_id == user.id)):
        db.delete(token)
    for other in db.scalars(select(OTPChallenge).where(
            OTPChallenge.phone == phone, OTPChallenge.consumed_at.is_(None))):
        other.consumed_at = time.time()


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
