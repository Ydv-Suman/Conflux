from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from sqlalchemy import text

from app.config import get_settings


class PrivateNetworkCORSMiddleware(CORSMiddleware):
    """Extend CORSMiddleware to handle Chrome's Private Network Access preflight."""
    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            from starlette.datastructures import Headers
            headers = Headers(scope=scope)
            # Intercept private-network preflight before parent rejects it
            if (scope["method"] == "OPTIONS"
                    and headers.get("access-control-request-private-network") == "true"):
                origin = headers.get("origin", "")
                if origin in self.allow_origins:
                    preflight_headers = {
                        "Access-Control-Allow-Origin": origin,
                        "Access-Control-Allow-Methods": ", ".join(self.allow_methods),
                        "Access-Control-Allow-Headers": ", ".join(sorted(self.allow_headers)),
                        "Access-Control-Allow-Private-Network": "true",
                        "Access-Control-Max-Age": "600",
                        "Vary": "Origin",
                    }
                    response = Response(status_code=200, headers=preflight_headers)
                    return await response(scope, receive, send)
        return await super().__call__(scope, receive, send)
from app.database import engine
from app.shared.errors import register_exception_handlers
from app.shared.idempotency import IdempotencyMiddleware
from app.worker.pool import start_pool, stop_pool


@asynccontextmanager
async def lifespan(app: FastAPI):
    start_pool()
    yield
    await stop_pool()
    await engine.dispose()


app = FastAPI(
    title="Conflux Agent Service",
    description="Task-scoped AI agent execution and orchestration for Conflux.",
    version="0.1.0",
    lifespan=lifespan,
)

settings = get_settings()

register_exception_handlers(app)

app.add_middleware(IdempotencyMiddleware)
app.add_middleware(
    PrivateNetworkCORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_methods=["GET", "POST", "DELETE", "PATCH"],
    allow_headers=["Authorization", "Idempotency-Key", "Content-Type", "Accept", "Last-Event-ID", "If-Match", "Access-Control-Request-Private-Network"],
)

from app.tasks.router import router as tasks_router
from app.runs.router import router as runs_router
from app.runs.sse import router as sse_router
from app.assistants.router import router as assistants_router
from app.conversations.router import router as conversations_router

app.include_router(tasks_router)
app.include_router(runs_router)
app.include_router(sse_router)
app.include_router(assistants_router)
app.include_router(conversations_router)


@app.get("/health", tags=["Health"])
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "agent-service"}


@app.get("/ready", tags=["Health"])
async def ready() -> dict[str, str]:
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
    return {"status": "ready", "service": "agent-service"}



from app.auth.dependencies import get_current_user
from app.auth.jwt import AuthenticatedUser
from app.auth.grpc_client import verify_membership
from fastapi import Depends, Query
import uuid


@app.get("/v1/access", tags=["Access"])
async def access_preflight(
    team_id: uuid.UUID = Query(),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    """Live exact-scope capability preflight."""
    membership = await verify_membership(team_id, user.user_id)
    return {
        "user_id": str(user.user_id),
        "team_id": str(team_id),
        "role": membership.role,
        "capabilities": membership.capabilities,
    }
