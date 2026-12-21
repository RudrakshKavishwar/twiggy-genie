"""Provider selection without sending a model request or exposing a key."""

import pytest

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
