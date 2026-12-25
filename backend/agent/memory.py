"""Persist only conversation state, never credentials or commerce records."""

from uuid import uuid4
import time

from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from backend.agent.constraints import Candidate, Limits
from backend.app.errors import fail
from backend.app.models import ChatSession
from backend.app.schemas import CartView, PreviewResponse


class PendingConfirmation(BaseModel):
    preview: PreviewResponse
    first_yes: bool = False


class Memory(BaseModel):
    hinglish: bool = False
    limits: Limits = Field(default_factory=Limits)
    history: list[dict[str, str]] = Field(default_factory=list)
    candidates: dict[str, Candidate] = Field(default_factory=dict)
    last_results: list[str] = Field(default_factory=list)
    shown_cards: list[str] = Field(default_factory=list)
    cart: CartView | None = None
    pending_confirmation: PendingConfirmation | None = None
    last_item: str | None = None
    last_order: str | None = None


class ChatStore:
    def __init__(self, database: Engine):
        self.database = database

    def claim(self, user_id: str, session_id: str | None) -> tuple[str, str, Memory]:
        turn_id = str(uuid4())
        with Session(self.database) as db, db.begin():
            if session_id is None:
                session_id = str(uuid4())
                row = ChatSession(id=session_id, user_id=user_id, state={})
                db.add(row)
            else:
                # Serialize claims for this conversation on SQLite and PostgreSQL.
                db.execute(update(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user_id)
                           .values(user_id=ChatSession.user_id), execution_options={"synchronize_session": False})
                row = db.scalar(select(ChatSession).where(ChatSession.id == session_id,
                                                          ChatSession.user_id == user_id))
                if row is None:
                    fail("SESSION_NOT_FOUND", "Chat session does not exist.", "Start a new chat.", 404)
            state = row.state
            if state.get("active_until", 0) > time.time():
                fail("CHAT_BUSY", "A turn is already running.", "Wait for the preceding response.", 409)
            memory = Memory.model_validate(state.get("memory", {}))
            persisted = memory.model_dump(mode="json")
            # A preview is consumed by the next message even if that turn crashes or disconnects.
            persisted["pending_confirmation"] = None
            row.state = {"memory": persisted, "active_turn": turn_id, "active_until": time.time() + 300}
        return session_id, turn_id, memory

    def finish(self, user_id: str, session_id: str, turn_id: str, memory: Memory) -> None:
        with Session(self.database) as db, db.begin():
            db.execute(update(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user_id)
                       .values(user_id=ChatSession.user_id), execution_options={"synchronize_session": False})
            row = db.scalar(select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user_id))
            if row is not None and row.state.get("active_turn") == turn_id:
                row.state = {"memory": memory.model_dump(mode="json")}
