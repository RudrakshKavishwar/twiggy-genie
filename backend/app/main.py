import os
import asyncio
import json
import re
import time
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException
from starlette.concurrency import run_in_threadpool
from starlette.routing import Route

from backend.agent.api import chat_router
from backend.agent.llm import create_model
from backend.app.db import engine, ensure_bonus_schema, initialize
from backend.app.errors import fail
from backend.app.group_api import group_router
from backend.app.models import OTPChallenge, Profile, User
from backend.app.schemas import (CartChange, CartView, Credentials, EvalProfile, MenuResponse, OrderView,
                                 OTPRequest, OTPResponse, OTPVerified, OTPVerify, PhoneLogin, PhoneOnly, PhoneOTPLogin, PhoneSignup,
                                 PinSetup, PlaceInput, PreviewInput, PreviewResponse, ProfileInput, SearchFilters,
                                 SearchResponse, Signup, TokenResponse)
from backend.mcp.server import MCPHttpEndpoint
from backend.services import auth, catalog, commerce
from backend.services.suggestions import Suggestions, suggest
from backend.services.transactions import invalidate_confirmations, lock_profile


def create_app(database=engine, *, model_factory=create_model, mcp_url=None, serverless=None) -> FastAPI:
    if serverless is None:
        serverless = bool(os.getenv("VERCEL"))
    mcp = MCPHttpEndpoint(database, per_request=serverless)

    @asynccontextmanager
    async def lifespan(_app):
        if serverless:
            yield
        else:
            initialize(database)
            async with mcp.run():
                yield

    app = FastAPI(title="Twiggy Genie", lifespan=lifespan)
    if serverless:
        @app.middleware("http")
        async def ensure_deployed_schema(request: Request, call_next):
            try:
                await run_in_threadpool(ensure_bonus_schema, database)
            except Exception as exc:
                import logging
                logging.getLogger(__name__).error("Schema readiness failed: %s", type(exc).__name__)
                return JSONResponse(status_code=503, content={"code": "SCHEMA_UNAVAILABLE",
                    "message": "Database schema is unavailable.", "suggestion": "Contact the service operator."})
            return await call_next(request)
    origins = [origin.strip() for origin in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",") if origin.strip()]
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST", "PUT", "OPTIONS"],
                           allow_headers=["Authorization", "Content-Type", "Mcp-Session-Id", "Mcp-Protocol-Version",
                                          "X-Group-Token", "X-Group-Participant"],
                           expose_headers=["Mcp-Session-Id"])

    @app.get("/health", include_in_schema=False)
    def health():
        with database.connect() as connection:
            connection.execute(text("SELECT 1"))
        provider = os.getenv("LLM_PROVIDER", "groq").strip().lower()
        defaults = {"groq": "openai/gpt-oss-20b", "gemini": "gemini-3.5-flash-lite",
                    "google": "gemini-3.5-flash-lite", "openrouter": "nvidia/nemotron-3.5-lightning:free"}
        model = os.getenv("LLM_MODEL", "").strip() or defaults.get(provider, "")
        revision = os.getenv("VERCEL_GIT_COMMIT_SHA", "").strip().lower()
        return {"status": "ok", "provider": provider if provider in defaults else "unknown",
                "model": model if re.fullmatch(r"[a-zA-Z0-9_./:-]{1,100}", model) else "unknown",
                "revision": revision if re.fullmatch(r"[0-9a-f]{40}", revision) else None}

    @app.exception_handler(HTTPException)
    async def handle_error(_request, exc):
        detail = exc.detail
        if not isinstance(detail, dict):
            detail = {"code": "HTTP_ERROR", "message": str(detail), "suggestion": "Check the request."}
        return JSONResponse(status_code=exc.status_code, content=detail, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request, exc):
        return JSONResponse(status_code=422, content={"code": "VALIDATION_ERROR",
                            "message": "; ".join(error["msg"] for error in exc.errors()),
                            "suggestion": "Correct the request fields."})

    def session():
        with Session(database) as db:
            yield db

    bearer = HTTPBearer(auto_error=False)

    def current_profile(db: Session = Depends(session),
                        credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> Profile:
        if credentials is None:
            fail("UNAUTHORIZED", "Bearer token required.", "Sign in first.", 401)
        return auth.authenticate(db, credentials.credentials)

    def otp_limit(db: Session, action: str, phone: str | None, request: Request):
        from backend.services.rate_limit import check_otp_limit
        check_otp_limit(db, action, phone, request.client.host if request.client else "unknown")

    @app.post("/api/auth/otp/request", response_model=OTPResponse, response_model_exclude_none=True)
    def request_otp(body: OTPRequest, request: Request, db: Session = Depends(session)):
        otp_limit(db, "send", body.phone, request)
        result = auth.request_otp(db, body.phone, body.purpose)
        db.commit()
        return result

    @app.post("/api/auth/otp/verify", response_model=OTPVerified)
    def verify_otp(body: OTPVerify, request: Request, db: Session = Depends(session)):
        challenge = db.get(OTPChallenge, body.challenge_id)
        otp_limit(db, "verify", challenge.phone if challenge else None, request)
        challenge = auth.verify_otp(db, body.challenge_id, body.otp)
        db.commit()
        registered = None
        if challenge.purpose in {"login", "reset_pin"}:
            from backend.app.models import User
            from sqlalchemy import select
            registered = db.scalar(select(User.id).where(User.phone == challenge.phone)) is not None
        return {"challenge_id": challenge.id, "verified": True, "registered": registered}

    # Named aliases keep the two-step web flow discoverable in API clients.
    @app.post("/api/auth/signup/request-otp", response_model=OTPResponse, response_model_exclude_none=True)
    def signup_request_otp(body: PhoneOnly, request: Request, db: Session = Depends(session)):
        otp_limit(db, "send", body.phone, request)
        result = auth.request_otp(db, body.phone, "signup")
        db.commit()
        return result

    @app.post("/api/auth/login/request-otp", response_model=OTPResponse, response_model_exclude_none=True)
    def login_request_otp(body: PhoneOnly, request: Request, db: Session = Depends(session)):
        otp_limit(db, "send", body.phone, request)
        result = auth.request_otp(db, body.phone, "login")
        db.commit()
        return result

    @app.post("/api/auth/signup", response_model=TokenResponse, status_code=201)
    def signup(body: Signup | PhoneSignup, db: Session = Depends(session)):
        try:
            if isinstance(body, PhoneSignup):
                token = auth.create_phone_user(db, body.phone, body.name, body.pin, body.profile, body.challenge_id)
            else:
                token = auth.create_user(db, body.email, auth.hasher.hash(body.password), body.profile)
            db.commit()
        except IntegrityError:
            db.rollback()
            fail("ACCOUNT_EXISTS", "That account is already registered.", "Sign in instead.", 409)
        return {"token": token}

    @app.post("/api/auth/login", response_model=TokenResponse)
    def login(body: Credentials | PhoneLogin, db: Session = Depends(session)):
        if isinstance(body, PhoneLogin):
            token = auth.phone_login(db, body.phone, body.pin, body.challenge_id)
        else:
            token = auth.login(db, body.email, body.password)
        db.commit()
        return {"token": token}

    @app.post("/api/auth/login/otp", response_model=TokenResponse)
    def login_with_otp(body: PhoneOTPLogin, db: Session = Depends(session)):
        token = auth.phone_otp_login(db, body.phone, body.challenge_id)
        db.commit()
        return {"token": token}

    @app.post("/api/auth/pin/setup", response_model=TokenResponse)
    def setup_pin(body: PinSetup, db: Session = Depends(session)):
        token = auth.setup_legacy_pin(db, body.phone, body.challenge_id, body.pin)
        db.commit()
        return {"token": token}

    @app.post("/api/auth/pin/reset")
    def reset_pin(body: PinSetup, db: Session = Depends(session)):
        auth.reset_pin(db, body.phone, body.challenge_id, body.pin)
        db.commit()
        return {"reset": True}

    @app.post("/api/eval/token", response_model=TokenResponse)
    def eval_token(body: EvalProfile, db: Session = Depends(session)):
        from backend.services.rate_limit import check_eval_limit
        check_eval_limit(db)
        token = auth.eval_user(db, body)
        db.commit()
        return {"token": token}

    @app.get("/api/auth/me")
    def account(current: Profile = Depends(current_profile), db: Session = Depends(session)):
        user = db.get(User, current.user_id)
        return {"name": user.name if user else None}

    @app.get("/api/profile", response_model=ProfileInput)
    def profile(current: Profile = Depends(current_profile)):
        return ProfileInput.model_validate(current, from_attributes=True)

    @app.get("/api/suggestions", response_model=Suggestions)
    def suggestions(current: Profile = Depends(current_profile), db: Session = Depends(session)):
        return suggest(db, current)

    @app.put("/api/profile", response_model=ProfileInput)
    def update_profile(body: ProfileInput, current: Profile = Depends(current_profile),
                       db: Session = Depends(session)):
        lock_profile(db, current)
        for key, value in body.model_dump().items():
            setattr(current, key, value)
        invalidate_confirmations(db, current.user_id)
        db.commit()
        return body

    @app.get("/api/restaurants/search", response_model=SearchResponse)
    def search(filters: Annotated[SearchFilters, Query()], current: Profile = Depends(current_profile),
               db: Session = Depends(session)):
        return catalog.search(db, current, filters)

    @app.get("/api/restaurants/{restaurant_id}/menu", response_model=MenuResponse)
    def menu(restaurant_id: str, current: Profile = Depends(current_profile),
             db: Session = Depends(session)):
        return catalog.menu(db, current, restaurant_id)

    @app.get("/api/cart", response_model=CartView)
    def view_cart(current: Profile = Depends(current_profile), db: Session = Depends(session)):
        return commerce.view_cart(db, current)

    @app.get("/api/carts", response_model=list[CartView])
    def list_carts(current: Profile = Depends(current_profile), db: Session = Depends(session)):
        return commerce.list_carts(db, current)

    @app.post("/api/carts/{restaurant_id}/select", response_model=CartView)
    def select_cart(restaurant_id: str, current: Profile = Depends(current_profile), db: Session = Depends(session)):
        result = commerce.select_cart(db, current, restaurant_id)
        db.commit()
        return result

    @app.post("/api/cart/items", response_model=CartView)
    def change_cart(body: CartChange, current: Profile = Depends(current_profile), db: Session = Depends(session)):
        result = commerce.change_cart(db, current, body)
        db.commit()
        return result

    @app.post("/api/orders/preview", response_model=PreviewResponse)
    def preview_order(body: PreviewInput, current: Profile = Depends(current_profile), db: Session = Depends(session)):
        result = commerce.preview_order(db, current, body)
        db.commit()
        return result

    @app.post("/api/orders/place", response_model=OrderView)
    def place_order(body: PlaceInput, current: Profile = Depends(current_profile), db: Session = Depends(session)):
        result = commerce.place_order(db, current, body)
        db.commit()
        return result

    @app.get("/api/orders", response_model=list[OrderView])
    def order_history(current: Profile = Depends(current_profile), db: Session = Depends(session)):
        return commerce.list_orders(db, current)

    @app.get("/api/orders/{order_id}", response_model=OrderView)
    def track_order(order_id: str, current: Profile = Depends(current_profile), db: Session = Depends(session)):
        return commerce.track_order(db, current, order_id)

    @app.get("/api/orders/{order_id}/events")
    def order_updates(order_id: str, credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
        if credentials is None:
            fail("UNAUTHORIZED", "Bearer token required.", "Sign in first.", 401)
        token = credentials.credentials

        def snapshot():
            with Session(database) as db:
                current = auth.authenticate(db, token)
                return commerce.track_order(db, current, order_id).model_dump(mode="json")

        initial = snapshot()  # Reject unauthorized or unknown orders before opening the stream.

        async def events():
            current, previous = initial, None
            deadline = time.monotonic() + 45
            while True:
                status = current["status"]
                if status != previous:
                    yield "event: order\ndata: " + json.dumps(current, ensure_ascii=False) + "\n\n"
                    previous = status
                else:
                    yield ": keepalive\n\n"
                if status in ("DELIVERED", "CANCELLED") or time.monotonic() >= deadline:
                    return
                await asyncio.sleep(2)
                try:
                    current = await run_in_threadpool(snapshot)
                except HTTPException:
                    return  # Authentication expired or access was revoked.

        return StreamingResponse(events(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})

    @app.post("/api/orders/{order_id}/cancel", response_model=OrderView)
    def cancel_order(order_id: str, current: Profile = Depends(current_profile), db: Session = Depends(session)):
        result = commerce.cancel_order(db, current, order_id)
        db.commit()
        return result

    app.include_router(chat_router(database, model_factory, mcp_url, local_app=app))
    app.include_router(group_router(session, current_profile))
    app.router.routes.append(Route("/mcp", endpoint=mcp, include_in_schema=False))
    return app


app = create_app()
