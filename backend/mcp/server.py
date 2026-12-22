"""Authenticated stateless Streamable HTTP transport using the official MCP SDK."""

import logging
import os
from contextlib import asynccontextmanager

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import ValidationError
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import Receive, Scope, Send

from backend.app.models import Profile
from backend.mcp.tools import TOOLS, ToolError, execute_tool
from backend.services.auth import authenticate

logger = logging.getLogger(__name__)

LOCAL_HOSTS = "127.0.0.1,127.0.0.1:*,localhost,localhost:*,[::1],[::1]:*"
LOCAL_ORIGINS = "http://127.0.0.1:*,http://localhost:*,http://[::1]:*"


def security_settings() -> TransportSecuritySettings:
    hosts = os.getenv("MCP_ALLOWED_HOSTS", LOCAL_HOSTS)
    origins = os.getenv("MCP_ALLOWED_ORIGINS", LOCAL_ORIGINS)
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[host.strip() for host in hosts.split(",") if host.strip()],
        allowed_origins=[origin.strip() for origin in origins.split(",") if origin.strip()],
    )


def error_result(error: ToolError) -> types.CallToolResult:
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=error.model_dump_json())],
        isError=True,
    )


def authenticate_request(database: Engine, token: str) -> str:
    with Session(database) as db:
        return authenticate(db, token).user_id


def call_for_user(database: Engine, user_id: str, name: str, arguments: dict) -> dict:
    with Session(database) as db, db.begin():
        profile = db.get(Profile, user_id)
        if profile is None:
            raise HTTPException(401, detail={"code": "UNAUTHORIZED", "message": "Profile unavailable.",
                                            "suggestion": "Sign in again."})
        return execute_tool(db, profile, TOOLS[name], arguments)


def create_server(database: Engine) -> Server:
    server = Server("Twiggy Genie")

    @server.list_tools()
    async def list_tools() -> list[types.Tool]:
        return [types.Tool(name=name, description=spec.description,
                           inputSchema=spec.input_model.model_json_schema(),
                           outputSchema=spec.output_model.model_json_schema())
                for name, spec in TOOLS.items()]

    @server.call_tool(validate_input=False)
    async def call_tool(name: str, arguments: dict) -> dict | types.CallToolResult:
        request = server.request_context.request
        user_id = getattr(request.state, "twiggy_user_id", None) if isinstance(request, Request) else None
        if user_id is None:
            return error_result(ToolError(code="UNAUTHORIZED", message="Bearer token required.",
                                          suggestion="Sign in first."))
        if name not in TOOLS:
            return error_result(ToolError(code="TOOL_NOT_FOUND", message="Unknown tool.",
                                          suggestion="List the available tools."))
        try:
            # Pydantic performs validation here so even malformed tool arguments receive structured errors.
            return await run_in_threadpool(call_for_user, database, user_id, name, arguments)
        except ValidationError as exc:
            message = "; ".join(error["msg"] for error in exc.errors())
            return error_result(ToolError(code="VALIDATION_ERROR", message=message,
                                          suggestion="Correct the tool arguments."))
        except HTTPException as exc:
            try:
                error = ToolError.model_validate(exc.detail)
            except ValidationError:
                error = ToolError(code="INTERNAL_ERROR", message="The tool could not complete.",
                                  suggestion="Retry or check the cart before continuing.")
            return error_result(error)
        except Exception as exc:
            logger.error("Commerce tool %s failed: %s", name, type(exc).__name__)
            return error_result(ToolError(code="INTERNAL_ERROR", message="The tool could not complete.",
                                          suggestion="Retry or check the cart before continuing."))

    return server


class MCPHttpEndpoint:
    """Authenticate every request before handing it to the SDK transport."""

    def __init__(self, database: Engine, per_request: bool = False):
        self.database = database
        self.per_request = per_request
        self.manager: StreamableHTTPSessionManager | None = None

    @asynccontextmanager
    async def run(self):
        # The SDK manager is single-use; recreate it for each FastAPI lifespan.
        manager = StreamableHTTPSessionManager(
            app=create_server(self.database), stateless=True, json_response=True,
            security_settings=security_settings(),
        )
        async with manager.run():
            self.manager = manager
            try:
                yield
            finally:
                self.manager = None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        request = Request(scope, receive)
        headers = request.headers.getlist("authorization")
        scheme, _, token = headers[0].partition(" ") if len(headers) == 1 else ("", "", "")
        try:
            if scheme.lower() != "bearer" or not token or any(char.isspace() for char in token):
                raise HTTPException(401, detail={"code": "UNAUTHORIZED", "message": "Bearer token required.",
                                                "suggestion": "Sign in first."})
            request.state.twiggy_user_id = await run_in_threadpool(authenticate_request, self.database, token)
        except HTTPException as exc:
            response = JSONResponse(exc.detail, status_code=exc.status_code,
                                    headers={"WWW-Authenticate": "Bearer"})
            await response(scope, receive, send)
            return
        except Exception as exc:
            logger.error("MCP authentication failed: %s", type(exc).__name__)
            response = JSONResponse({"code": "AUTH_UNAVAILABLE", "message": "Authentication unavailable.",
                                     "suggestion": "Retry shortly."}, status_code=503)
            await response(scope, receive, send)
            return
        if self.per_request:
            # The SDK manager owns a task group. Scope it to this request on
            # platforms that do not run ASGI lifespan events.
            manager = StreamableHTTPSessionManager(
                app=create_server(self.database), stateless=True, json_response=True,
                security_settings=security_settings(),
            )
            async with manager.run():
                await manager.handle_request(scope, receive, send)
            return
        manager = self.manager
        if manager is None:
            response = JSONResponse({"code": "MCP_UNAVAILABLE", "message": "MCP transport is unavailable.",
                                     "suggestion": "Retry shortly."}, status_code=503)
            await response(scope, receive, send)
            return
        await manager.handle_request(scope, receive, send)
