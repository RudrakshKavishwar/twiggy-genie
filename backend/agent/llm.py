"""Environment-configured model construction. Tests inject a fake model."""

import os
from typing import Protocol, Sequence

from langchain_core.messages import AIMessage, BaseMessage


class BoundModel(Protocol):
    async def ainvoke(self, messages: Sequence[BaseMessage]) -> AIMessage: ...


class ToolModel(Protocol):
    def bind_tools(self, tools: list[dict]) -> BoundModel: ...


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
        return ChatGoogleGenerativeAI(model=model or "gemini-3.8-flash", api_key=key, temperature=0,
                                      max_output_tokens=1200, max_retries=0, timeout=35)
    if provider == "openrouter":
        from langchain_openrouter import ChatOpenRouter

        key = key or os.getenv("OPENROUTER_API_KEY")
        if not key:
            raise RuntimeError("Configure OPENROUTER_API_KEY")
        return ChatOpenRouter(model=model or "nvidia/nemotron-3.5-lightning:free", api_key=key,
                              temperature=0, max_tokens=1200, max_retries=0, timeout=35)
    raise RuntimeError("Unsupported LLM_PROVIDER")
