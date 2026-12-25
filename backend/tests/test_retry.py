import asyncio

import httpx
import pytest

from backend.agent import retry


class ProviderError(Exception):
    def __init__(self, message, retry_after=None):
        headers = {"retry-after": str(retry_after)} if retry_after is not None else {}
        self.response = httpx.Response(429, headers=headers, json={"error": {"message": message}})


def test_minute_retry_respects_retry_after(monkeypatch):
    waits = []
    async def sleep(seconds):
        waits.append(seconds)
    monkeypatch.setattr(asyncio, "sleep", sleep)
    class Model:
        calls = 0
        async def ainvoke(self, messages):
            self.calls += 1
            if self.calls == 1:
                raise ProviderError("tokens per minute exceeded", 2.5)
            return "ok"
    model = Model()
    assert asyncio.run(retry.invoke_with_retry(model, [])) == "ok"
    assert model.calls == 2 and waits == [2.5]


def test_daily_limit_is_not_retried(monkeypatch):
    class Model:
        calls = 0
        async def ainvoke(self, messages):
            self.calls += 1
            raise ProviderError("tokens per day exceeded", 60)
    model = Model()
    with pytest.raises(ProviderError):
        asyncio.run(retry.invoke_with_retry(model, []))
    assert model.calls == 1


def test_other_error_classification():
    assert retry.classify(RuntimeError("not a provider error")) == ("other", None)


def test_temporary_provider_failure_retries_with_header(monkeypatch):
    import httpx

    waits = []

    async def sleep(delay):
        waits.append(delay)

    class Model:
        attempts = 0

        async def ainvoke(self, messages):
            self.attempts += 1
            if self.attempts == 1:
                response = httpx.Response(503, headers={"Retry-After": "2"},
                                          request=httpx.Request("POST", "https://example.com"))
                response.raise_for_status()
            return "ok"

    monkeypatch.setattr(retry.asyncio, "sleep", sleep)
    assert asyncio.run(retry.invoke_with_retry(Model(), [])) == "ok"
    assert waits == [2]
