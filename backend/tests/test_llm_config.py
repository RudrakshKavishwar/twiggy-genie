"""Provider selection without sending a model request or exposing a key."""

import pytest
import asyncio
import json
import httpx
from langchain_core.messages import HumanMessage

from backend.agent import llm
from backend.agent.llm import create_model


def test_openrouter_requires_its_key(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openrouter")
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="Configure OPENROUTER_API_KEY"):
        create_model()


def test_openrouter_model_binds_tools(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openrouter")
    monkeypatch.setenv("LLM_MODEL", "nvidia/nemotron-3.5-lightning:free")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    model = create_model()
    assert model.model == "nvidia/nemotron-3.5-lightning:free"
    bound = model.bind_tools([{
        "type": "function",
        "function": {"name": "ping", "description": "Ping", "parameters": {"type": "object", "properties": {}}},
    }])
    assert bound is not None


def test_openrouter_parses_tool_call_without_network(monkeypatch):
    monkeypatch.setenv("OPENROUTER_MAX_TOKENS", "500")
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer test-key"
        assert request.url.path == "/api/v1/chat/completions"
        payload = json.loads(request.read())
        assert payload["max_tokens"] == 500
        assert payload["tools"][0]["function"]["name"] == "ping"
        return httpx.Response(200, json={"choices": [{"message": {
            "content": None, "tool_calls": [{"id": "call-1", "function": {
                "name": "ping", "arguments": "{}"}}]}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}})

    original_client = httpx.AsyncClient
    monkeypatch.setattr(llm.httpx, "AsyncClient", lambda **kwargs: original_client(
        transport=httpx.MockTransport(respond), **kwargs))
    bound = llm.OpenRouterModel("test/model", "test-key").bind_tools([{
        "type": "function", "function": {"name": "ping", "description": "Ping",
                                         "parameters": {"type": "object", "properties": {}}}}])
    reply = asyncio.run(bound.ainvoke([HumanMessage(content="Call ping")]))
    assert reply.tool_calls == [{"name": "ping", "args": {}, "id": "call-1", "type": "tool_call"}]
    assert reply.usage_metadata["total_tokens"] == 15
