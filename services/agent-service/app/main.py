from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.config import get_settings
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
    CORSMiddleware,
    allow_origins=settings.cors_allowed_origins,
    allow_methods=["GET", "POST", "DELETE", "PATCH"],
    allow_headers=["Authorization", "Idempotency-Key", "Content-Type", "Accept", "Last-Event-ID", "If-Match"],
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
