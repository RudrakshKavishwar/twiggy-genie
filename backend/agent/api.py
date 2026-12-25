"""Authenticated streaming chat API. Commerce is accessed only through MCP HTTP."""

import json
import logging
import os
from typing import Callable
from urllib.parse import urlsplit

import anyio
import httpx
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from pydantic import Field
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from backend.agent.graph import MODEL_TOOLS, Turn, graph, localize_answer
from backend.agent.llm import ToolModel, create_model
from backend.agent.memory import ChatStore
from backend.app.errors import fail
from backend.app.schemas import Input, OrderView, ProfileInput
from backend.services.auth import authenticate

logger = logging.getLogger(__name__)


class ChatInput(Input):
    message: str = Field(min_length=1, max_length=4000)
    session_id: str | None = Field(default=None, min_length=1, max_length=128)


def sse(event: dict) -> str:
    return f"event: {event['type']}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"


def identity(database: Engine, token: str) -> tuple[str, ProfileInput]:
    with Session(database) as db:
        profile = authenticate(db, token)
        return profile.user_id, ProfileInput.model_validate(profile, from_attributes=True)


def chat_router(database: Engine, model_factory: Callable[[], ToolModel] = create_model,
                mcp_url: str | None = None, local_app=None) -> APIRouter:
    router = APIRouter(prefix="/api")
    bearer = HTTPBearer(auto_error=False)
    store = ChatStore(database)

    @router.post("/chat")
    async def chat(body: ChatInput, credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
        if credentials is None:
            fail("UNAUTHORIZED", "Bearer token required.", "Sign in first.", 401)
        if not body.message.strip():
            fail("VALIDATION_ERROR", "Message is empty.", "Enter a message.", 422)
        token = credentials.credentials
        user_id, profile = await run_in_threadpool(identity, database, token)
        session_id, turn_id, memory = await run_in_threadpool(store.claim, user_id, body.session_id)
        url = mcp_url or (None if os.getenv("VERCEL") else os.getenv("MCP_URL"))
        use_local = local_app is not None and not url
        if not url:
            url = "http://127.0.0.1/mcp"

        async def stream():
            turn: Turn | None = None
            stored = False
            try:
                yield sse({"type": "session", "session_id": session_id})
                try:
                    with anyio.fail_after(120):
                        async with httpx.AsyncClient(headers={"Authorization": f"Bearer {token}"},
                                                      timeout=30,
                                                      transport=(httpx.ASGITransport(app=local_app)
                                                                 if use_local
                                                                 else None)) as http:
                            async with streamable_http_client(url, http_client=http) as (read, write, _):
                                async with ClientSession(read, write) as client:
                                    await client.initialize()
                                    tools = (await client.list_tools()).tools
                                    definitions = [
                                        {"type": "function", "function": {"name": tool.name,
                                         "description": tool.description, "parameters": tool.inputSchema}}
                                        for tool in tools if tool.name in MODEL_TOOLS
                                    ]
                                    if {tool["function"]["name"] for tool in definitions} != MODEL_TOOLS:
                                        raise RuntimeError("MCP catalog is incomplete")
                                    async def recent_orders() -> list[OrderView]:
                                        origin = urlsplit(url)
                                        response = await http.get(f"{origin.scheme}://{origin.netloc}/api/orders")
                                        response.raise_for_status()
                                        return [OrderView.model_validate(row) for row in response.json()]

                                    async def suggestions() -> dict:
                                        origin = urlsplit(url)
                                        response = await http.get(f"{origin.scheme}://{origin.netloc}/api/suggestions")
                                        response.raise_for_status()
                                        return response.json()

                                    turn = Turn(client, definitions, model_factory, profile, memory,
                                                body.message.strip(), recent_orders=recent_orders,
                                                suggestions=suggestions)
                                    async for event in graph.astream({"turn": turn}, stream_mode="custom",
                                                                     config={"recursion_limit": 24}):
                                        yield sse(event)
                except Exception as exc:
                    logger.warning("Chat turn failed: %s", type(exc).__name__)
                    memory.pending_confirmation = None
                    message = ("I couldn't complete the turn. Your cart is still available. "
                               "Please try again.")
                    if turn is not None:
                        turn.answer = message
                    yield sse({"type": "error", "code": "CHAT_UNAVAILABLE", "message": message})
                answer = turn.answer if turn and turn.answer else (
                    "I couldn't complete the turn. Your cart is still available. Please try again.")
                if turn:
                    answer = localize_answer(turn, answer)
                memory.history = (memory.history + [{"role": "user", "text": body.message},
                                                    {"role": "assistant", "text": answer}])[-12:]
                # Bound stored catalog context while retaining all current cart items.
                keep = set(memory.last_results)
                if memory.cart:
                    keep.update(item.dish_id for item in memory.cart.items)
                memory.candidates = {key: value for key, value in memory.candidates.items() if key in keep}
                cards = turn.safe_cards() if turn else []
                memory.shown_cards = [card["id"] for card in cards]
                if cards:
                    yield sse({"type": "dish_cards", "result": cards})
                yield sse({"type": "delta", "text": answer})
                await run_in_threadpool(store.finish, user_id, session_id, turn_id, memory)
                stored = True
                yield sse({"type": "done", "session_id": session_id, "tool_calls": turn.calls if turn else 0,
                           "usage": (turn.usage or None) if turn else None,
                           "pending_confirmation": memory.pending_confirmation is not None,
                           "cart": memory.cart.model_dump(mode="json") if memory.cart else None})
            finally:
                if not stored:
                    memory.pending_confirmation = None
                    with anyio.CancelScope(shield=True):
                        await run_in_threadpool(store.finish, user_id, session_id, turn_id, memory)

        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    return router
