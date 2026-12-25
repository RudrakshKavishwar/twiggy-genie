import pytest
from fastapi.testclient import TestClient
from backend.app.db import make_engine
from backend.app.main import create_app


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


def test_web_login_can_use_verified_otp_without_pin(database, monkeypatch):
    _, client = database
    monkeypatch.setenv("OTP_RESEND_COOLDOWN_SECONDS", "0")
    challenge = request(client, "9012345678", "signup")
    assert client.post("/api/auth/otp/verify", json={"challenge_id": challenge["challenge_id"],
                                                     "otp": challenge["demo_otp"]}).status_code == 200
    assert client.post("/api/auth/signup", json={"phone": "9012345678", "challenge_id": challenge["challenge_id"],
        "name": "OTP Login", "profile": PROFILE}).status_code == 201
    login_challenge = request(client, "9012345678", "login")
    assert client.post("/api/auth/otp/verify", json={"challenge_id": login_challenge["challenge_id"],
                                                     "otp": login_challenge["demo_otp"]}).status_code == 200
    logged = client.post("/api/auth/login/otp", json={"phone": "9012345678",
        "challenge_id": login_challenge["challenge_id"]})
    assert logged.status_code == 200, logged.text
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
    for _ in range(5):
        login_otp = request(client, "9987654321", "login")
        client.post("/api/auth/otp/verify", json={"challenge_id": login_otp["challenge_id"], "otp": login_otp["demo_otp"]})
        assert client.post("/api/auth/login", json={"phone": "9987654321", "challenge_id": login_otp["challenge_id"],
            "pin": "000000"}).status_code == 401
    locked_otp = request(client, "9987654321", "login")
    client.post("/api/auth/otp/verify", json={"challenge_id": locked_otp["challenge_id"], "otp": locked_otp["demo_otp"]})
    locked = client.post("/api/auth/login", json={"phone": "9987654321", "challenge_id": locked_otp["challenge_id"],
        "pin": "654321"})
    assert locked.status_code == 423 and locked.json()["code"] == "PIN_LOCKED"
