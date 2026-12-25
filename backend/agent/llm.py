"""Environment-configured model construction. Tests inject a fake model."""

import os
import json
from typing import Protocol, Sequence

import httpx
from langchain_core.messages import AIMessage, BaseMessage, convert_to_openai_messages


class BoundModel(Protocol):
    async def ainvoke(self, messages: Sequence[BaseMessage]) -> AIMessage: ...


class ToolModel(Protocol):
    def bind_tools(self, tools: list[dict]) -> BoundModel: ...


class OpenRouterModel:
    """OpenAI-compatible OpenRouter calls with a bounded HTTP timeout."""

    def __init__(self, model: str, key: str):
        self.model = model
        self.key = key

    def bind_tools(self, tools: list[dict]) -> BoundModel:
        return OpenRouterBound(self.model, self.key, tools)


class OpenRouterBound:
    def __init__(self, model: str, key: str, tools: list[dict]):
        self.model = model
        self.key = key
        self.tools = tools

    async def ainvoke(self, messages: Sequence[BaseMessage]) -> AIMessage:
        payload = {"model": self.model, "messages": convert_to_openai_messages(messages),
                   "tools": self.tools, "temperature": 0,
                   "max_tokens": max(200, int(os.getenv("OPENROUTER_MAX_TOKENS", "500")))}
        async with httpx.AsyncClient(timeout=35) as client:
            response = await client.post("https://openrouter.ai/api/v1/chat/completions",
                                         headers={"Authorization": f"Bearer {self.key}"}, json=payload)
            response.raise_for_status()
        data = response.json()
        choice = data["choices"][0]["message"]
        calls = [{"name": call["function"]["name"],
                  "args": json.loads(call["function"]["arguments"]), "id": call["id"]}
                 for call in choice.get("tool_calls") or []]
        usage = data.get("usage") or {}
        return AIMessage(content=choice.get("content") or "", tool_calls=calls,
                         usage_metadata={"input_tokens": usage.get("prompt_tokens", 0),
                                         "output_tokens": usage.get("completion_tokens", 0),
                                         "total_tokens": usage.get("total_tokens", 0)})


def create_model() -> ToolModel:
    provider = os.getenv("LLM_PROVIDER", "groq").strip().lower()
    model = os.getenv("LLM_MODEL", "").strip()
    key = os.getenv("LLM_API_KEY") or None
    if provider == "groq":
        from langchain_groq import ChatGroq

        key = key or os.getenv("GROQ_API_KEY")
        if not key:
            raise RuntimeError("Configure GROQ_API_KEY")
        return ChatGroq(model=model or "openai/gpt-oss-20b", api_key=key, temperature=0,
                        max_tokens=1200, max_retries=0, timeout=35)
    if provider in {"gemini", "google"}:
        from langchain_google_genai import ChatGoogleGenerativeAI

        key = key or os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("Configure GOOGLE_API_KEY or GEMINI_API_KEY")
        return ChatGoogleGenerativeAI(model=model or "gemini-3.5-flash-lite", api_key=key, temperature=0,
                                      max_output_tokens=1200, max_retries=0, timeout=35)
    if provider == "openrouter":
        key = key or os.getenv("OPENROUTER_API_KEY")
        if not key:
            raise RuntimeError("Configure OPENROUTER_API_KEY")
        return OpenRouterModel(model or "nvidia/nemotron-3.5-lightning:free", key)
    raise RuntimeError("Unsupported LLM_PROVIDER")
