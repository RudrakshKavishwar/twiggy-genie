import pytest
import time
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from backend.app.db import make_engine
from backend.app.main import create_app
from backend.app.models import OTPChallenge, User


@pytest.fixture(scope="module")
def database():
    engine = make_engine("sqlite:///:memory:")
    with TestClient(create_app(engine)) as client:
        yield engine, client
    engine.dispose()


PROFILE = {"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500,
           "lat": 12.9716, "lng": 77.5946}


def request(client, phone, purpose):
    response = client.post("/api/auth/otp/request", json={"phone": phone, "purpose": purpose})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["demo"] is True and len(body["demo_otp"]) == 6
    return body


def test_reset_pin_requires_own_verified_reset_challenge(database, monkeypatch):
    _, client = database
    monkeypatch.setenv("OTP_RESEND_COOLDOWN_SECONDS", "0")
    phone = "9234567890"
    signup = request(client, phone, "signup")
    assert client.post("/api/auth/otp/verify", json={"challenge_id": signup["challenge_id"], "otp": signup["demo_otp"]}).status_code == 200
    created = client.post("/api/auth/signup", json={"phone": phone, "challenge_id": signup["challenge_id"],
        "pin": "123456", "name": "Reset Test", "profile": PROFILE})
    assert created.status_code == 201
    login = request(client, phone, "login")
    assert client.post("/api/auth/otp/verify", json={"challenge_id": login["challenge_id"], "otp": login["demo_otp"]}).status_code == 200
    body = {"phone": phone, "challenge_id": login["challenge_id"], "pin": "654321"}
    assert client.post("/api/auth/pin/reset", json=body).status_code == 401
    reset = request(client, phone, "reset_pin")
    body["challenge_id"] = reset["challenge_id"]
    assert client.post("/api/auth/pin/reset", json=body).status_code == 401
    assert client.post("/api/auth/otp/verify", json={"challenge_id": reset["challenge_id"], "otp": reset["demo_otp"]}).status_code == 200
    assert client.post("/api/auth/pin/reset", json={**body, "phone": "9234567891"}).status_code == 401
    assert client.post("/api/auth/pin/reset", json=body).status_code == 200
    assert client.post("/api/auth/pin/reset", json=body).status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer " + created.json()["token"]}).status_code == 401
    fresh = request(client, phone, "login")
    assert client.post("/api/auth/otp/verify", json={"challenge_id": fresh["challenge_id"], "otp": fresh["demo_otp"]}).status_code == 200
    body.update(challenge_id=fresh["challenge_id"])
    assert client.post("/api/auth/login", json=body).status_code == 200


def test_unknown_phone_is_reported_only_after_otp_verification(database, monkeypatch):
    _, client = database
    monkeypatch.setenv("OTP_RESEND_COOLDOWN_SECONDS", "0")
    for purpose in ("login", "reset_pin"):
        challenge = request(client, "9678901234", purpose)
        assert "registered" not in challenge
        wrong = client.post("/api/auth/otp/verify", json={"challenge_id": challenge["challenge_id"], "otp": "nototp"})
        assert wrong.status_code == 422
        verified = client.post("/api/auth/otp/verify", json={"challenge_id": challenge["challenge_id"], "otp": challenge["demo_otp"]})
        assert verified.json()["registered"] is False


def test_phone_signup_otp_pin_and_login(database, monkeypatch):
    _, client = database
    monkeypatch.setenv("OTP_RESEND_COOLDOWN_SECONDS", "0")
    challenge = request(client, "+91 98765-43210", "signup")
    assert client.post("/api/auth/otp/verify", json={"challenge_id": challenge["challenge_id"],
                                                     "otp": "000000"}).status_code == 401
    verified = client.post("/api/auth/otp/verify", json={"challenge_id": challenge["challenge_id"],
                                                         "otp": challenge["demo_otp"]})
    assert verified.status_code == 200
    signup = client.post("/api/auth/signup", json={"phone": "9876543210",
        "challenge_id": challenge["challenge_id"], "pin": "123456", "name": "Rudra", "profile": PROFILE})
    assert signup.status_code == 201, signup.text
    login_challenge = request(client, "9876543210", "login")
    assert client.post("/api/auth/otp/verify", json={"challenge_id": login_challenge["challenge_id"],
                                                     "otp": login_challenge["demo_otp"]}).status_code == 200
    logged = client.post("/api/auth/login", json={"phone": "+919876543210",
        "challenge_id": login_challenge["challenge_id"], "pin": "123456"})
    assert logged.status_code == 200
    assert client.get("/api/profile", headers={"Authorization": "Bearer " + logged.json()["token"]}).status_code == 200


def test_legacy_account_requires_pin_setup_after_otp(database, monkeypatch):
    engine, client = database
    monkeypatch.setenv("OTP_RESEND_COOLDOWN_SECONDS", "0")
    challenge = request(client, "9012345678", "signup")
    assert client.post("/api/auth/otp/verify", json={"challenge_id": challenge["challenge_id"],
                                                     "otp": challenge["demo_otp"]}).status_code == 200
    assert client.post("/api/auth/signup", json={"phone": "9012345678", "challenge_id": challenge["challenge_id"],
        "pin": "123456", "name": "OTP Login", "profile": PROFILE}).status_code == 201
    with Session(engine) as db, db.begin():
        db.query(User).filter(User.phone == "9012345678").one().pin_hash = None
    login_challenge = request(client, "9012345678", "login")
    assert client.post("/api/auth/otp/verify", json={"challenge_id": login_challenge["challenge_id"],
                                                     "otp": login_challenge["demo_otp"]}).status_code == 200
    logged = client.post("/api/auth/login/otp", json={"phone": "9012345678",
        "challenge_id": login_challenge["challenge_id"]})
    assert logged.status_code == 401 and logged.json()["code"] == "PIN_REQUIRED"
    body = {"phone": "9012345678", "challenge_id": login_challenge["challenge_id"], "pin": "123456"}
    assert client.post("/api/auth/login", json=body).json()["code"] == "PIN_SETUP_REQUIRED"
    logged = client.post("/api/auth/pin/setup", json=body)
    assert logged.status_code == 200
    assert client.post("/api/auth/pin/setup", json=body).status_code == 401
    headers = {"Authorization": "Bearer " + logged.json()["token"]}
    assert client.get("/api/auth/me", headers=headers).json() == {"name": "OTP Login"}
    assert client.get("/api/auth/me").status_code == 401
    other = client.post("/api/eval/token", json={"diet": "veg", "allergens": [],
                                                "city": "Pune", "budget": 500})
    assert client.get("/api/auth/me", headers={
        "Authorization": "Bearer " + other.json()["token"]}).json() == {"name": None}


def test_otp_attempt_limit_and_resend_cooldown(database, monkeypatch):
    _, client = database
    monkeypatch.setenv("OTP_RESEND_COOLDOWN_SECONDS", "60")
    first = request(client, "9123456789", "login")
    assert client.post("/api/auth/otp/request", json={"phone": "9123456789", "purpose": "login"}).status_code == 429
    for _ in range(5):
        assert client.post("/api/auth/otp/verify", json={"challenge_id": first["challenge_id"], "otp": "111111"}).status_code == 401
    locked = client.post("/api/auth/otp/verify", json={"challenge_id": first["challenge_id"], "otp": "111111"})
    assert locked.status_code == 429 and locked.json()["code"] == "OTP_ATTEMPTS_EXCEEDED"


def test_phone_validation_rejects_non_indian_numbers(database):
    _, client = database
    response = client.post("/api/auth/otp/request", json={"phone": "12345", "purpose": "login"})
    assert response.status_code == 422


def test_pin_locks_after_five_wrong_attempts(database, monkeypatch):
    _, client = database
    monkeypatch.setenv("OTP_RESEND_COOLDOWN_SECONDS", "0")
    challenge = request(client, "9987654321", "signup")
    client.post("/api/auth/otp/verify", json={"challenge_id": challenge["challenge_id"], "otp": challenge["demo_otp"]})
    assert client.post("/api/auth/signup", json={"phone": "9987654321", "challenge_id": challenge["challenge_id"],
        "pin": "654321", "name": "Lock Test", "profile": PROFILE}).status_code == 201
    login_otp = request(client, "9987654321", "login")
    client.post("/api/auth/otp/verify", json={"challenge_id": login_otp["challenge_id"], "otp": login_otp["demo_otp"]})
    for _ in range(5):
        assert client.post("/api/auth/login", json={"phone": "9987654321", "challenge_id": login_otp["challenge_id"],
            "pin": "000000"}).status_code == 401
    locked = client.post("/api/auth/login", json={"phone": "9987654321", "challenge_id": login_otp["challenge_id"],
        "pin": "654321"})
    assert locked.status_code == 423 and locked.json()["code"] == "PIN_LOCKED"
    engine, _ = database
    with Session(engine) as db, db.begin():
        user = db.query(User).filter(User.phone == "9987654321").one()
        assert user.pin_hash.startswith("$argon2")
        assert 890 < user.pin_locked_until - time.time() <= 900
        user.pin_locked_until = time.time() - 1
    assert client.post("/api/auth/login", json={"phone": "9987654321",
        "challenge_id": login_otp["challenge_id"], "pin": "654321"}).status_code == 200


def test_otp_is_hashed_and_expires(database, monkeypatch):
    engine, client = database
    monkeypatch.setenv("OTP_RESEND_COOLDOWN_SECONDS", "0")
    challenge = request(client, "9234567890", "signup")
    with Session(engine) as db, db.begin():
        stored = db.get(OTPChallenge, challenge["challenge_id"])
        assert stored.otp_hash.startswith("$argon2") and challenge["demo_otp"] not in stored.otp_hash
        assert 295 < stored.expires_at - time.time() <= 300
        stored.expires_at = time.time() - 1
    response = client.post("/api/auth/otp/verify", json={"challenge_id": challenge["challenge_id"],
                                                       "otp": challenge["demo_otp"]})
    assert response.json()["code"] == "OTP_EXPIRED"


def test_non_demo_never_returns_code_and_requires_sender(database, monkeypatch):
    _, client = database
    from backend.services import auth
    sent = []
    monkeypatch.setenv("OTP_MODE", "production")
    monkeypatch.setattr(auth, "deliver_otp", lambda phone, code: sent.append((phone, code)))
    response = client.post("/api/auth/otp/request", json={"phone": "9345678901", "purpose": "signup"})
    assert response.status_code == 200 and sent
    assert response.json()["demo"] is False and "demo_otp" not in response.json()


def test_missing_sender_fails_closed(database, monkeypatch):
    _, client = database
    monkeypatch.setenv("OTP_MODE", "production")
    monkeypatch.delenv("OTP_SENDER_MODULE", raising=False)
    response = client.post("/api/auth/otp/request", json={"phone": "9345678902", "purpose": "signup"})
    assert response.status_code == 503 and response.json()["code"] == "OTP_SENDER_UNAVAILABLE"


def test_send_and_verify_limits_are_persisted(database, monkeypatch):
    engine, client = database
    from backend.services.rate_limit import check_otp_limit
    from fastapi import HTTPException
    monkeypatch.setenv("OTP_RESEND_COOLDOWN_SECONDS", "0")
    for _ in range(5):
        request(client, "9456789012", "signup")
    blocked = client.post("/api/auth/otp/request", json={"phone": "9456789012", "purpose": "login"})
    assert blocked.status_code == 429 and blocked.json()["code"] == "RATE_LIMITED"
    with Session(engine) as db:
        for _ in range(20):
            check_otp_limit(db, "verify", "9567890123", "test-ip-a")
        with pytest.raises(HTTPException) as exc:
            check_otp_limit(db, "verify", "9567890123", "test-ip-b")
        assert exc.value.status_code == 429
        for _ in range(30):
            check_otp_limit(db, "send", None, "test-ip-c")
        with pytest.raises(HTTPException) as exc:
            check_otp_limit(db, "send", None, "test-ip-c")
        assert exc.value.status_code == 429
