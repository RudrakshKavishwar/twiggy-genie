import pytest


@pytest.fixture(autouse=True)
def demo_otp_mode(monkeypatch):
    monkeypatch.setenv("OTP_MODE", "demo")
