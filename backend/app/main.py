import os
import time
from collections import deque
from contextlib import asynccontextmanager
from threading import Lock
from typing import Annotated

from fastapi import Depends, FastAPI, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from backend.app.db import engine, initialize
from backend.app.models import Confirmation, Profile
from backend.app.schemas import Credentials, EvalProfile, MenuResponse, ProfileInput, SearchFilters, SearchResponse, Signup, TokenResponse
from backend.services import auth, catalog


def create_app(database=engine) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app):
        initialize(database)
        yield

    app = FastAPI(title="Twiggy Genie", lifespan=lifespan)
    attempts: deque[float] = deque()
    rate_lock = Lock()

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
            catalog.fail("UNAUTHORIZED", "Bearer token required.", "Sign in first.", 401)
        return auth.authenticate(db, credentials.credentials)

    @app.post("/api/auth/signup", response_model=TokenResponse, status_code=201)
    def signup(body: Signup, db: Session = Depends(session)):
        try:
            token = auth.create_user(db, body.email, auth.hasher.hash(body.password), body.profile)
            db.commit()
        except IntegrityError:
            db.rollback()
            catalog.fail("EMAIL_EXISTS", "Email already registered.", "Sign in instead.", 409)
        return {"token": token}

    @app.post("/api/auth/login", response_model=TokenResponse)
    def login(body: Credentials, db: Session = Depends(session)):
        token = auth.login(db, body.email, body.password)
        db.commit()
        return {"token": token}

    @app.post("/api/eval/token", response_model=TokenResponse)
    def eval_token(body: EvalProfile, db: Session = Depends(session)):
        with rate_lock:
            now = time.monotonic()
            while attempts and attempts[0] <= now - 60:
                attempts.popleft()
            if len(attempts) >= int(os.getenv("EVAL_RATE_LIMIT", "60")):
                catalog.fail("RATE_LIMITED", "Too many eval requests.", "Wait one minute.", 429)
            attempts.append(now)
        token = auth.eval_user(db, body)
        db.commit()
        return {"token": token}

    @app.get("/api/profile", response_model=ProfileInput)
    def profile(current: Profile = Depends(current_profile)):
        return ProfileInput.model_validate(current, from_attributes=True)

    @app.put("/api/profile", response_model=ProfileInput)
    def update_profile(body: ProfileInput, current: Profile = Depends(current_profile),
                       db: Session = Depends(session)):
        for key, value in body.model_dump().items():
            setattr(current, key, value)
        db.execute(delete(Confirmation).where(Confirmation.user_id == current.user_id,
                                             Confirmation.consumed_at.is_(None)))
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

    return app


app = create_app()
