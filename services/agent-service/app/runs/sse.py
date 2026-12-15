"""SSE endpoint for run events with Last-Event-ID replay."""
import asyncio
import json
import uuid

from fastapi import APIRouter, Depends, Header, Query
from sse_starlette.sse import EventSourceResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.auth.grpc_client import verify_membership
from app.auth.jwt import AuthenticatedUser
from app.config import get_settings
from app.database import async_session, get_db
from app.runs.models import RunStatus
from app.runs import service
from app.tasks.service import get_task

router = APIRouter(tags=["SSE"])

_TERMINAL_STATUSES = {
    RunStatus.COMPLETED, RunStatus.FAILED,
    RunStatus.CANCELLED, RunStatus.TIMED_OUT,
}


async def _event_generator(
    run_id: uuid.UUID,
    last_sequence: int,
    user: AuthenticatedUser,
):
    settings = get_settings()

    while True:
        async with async_session() as db:
            # Reauthorize on each poll
            run = await service.get_run(db, run_id)
            task = await get_task(db, run.task_id)
            try:
                await verify_membership(task.team_id, user.user_id)
            except (PermissionError, ConnectionError):
                yield {
                    "event": "error",
                    "data": json.dumps({"code": "AUTH_REVOKED", "message": "Access revoked"}),
                }
                return

            events = await service.get_events(
                db, run_id, last_sequence, settings.sse_replay_batch_size,
            )

            for event in events:
                last_sequence = event.sequence
                yield {
                    "id": str(event.sequence),
                    "event": event.event_type,
                    "data": json.dumps(event.payload),
                }

            # If run is terminal and no more events, close
            if run.status in _TERMINAL_STATUSES and not events:
                return

        # Keepalive / poll interval
        yield {"event": "keepalive", "data": ""}
        await asyncio.sleep(settings.sse_keepalive_seconds)


@router.get("/v1/runs/{run_id}/stream")
async def stream_events(
    run_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
):
    """SSE stream for run events. Supports replay via Last-Event-ID header."""
    # Initial auth check
    async with async_session() as db:
        run = await service.get_run(db, run_id)
        task = await get_task(db, run.task_id)
        await verify_membership(task.team_id, user.user_id)

    last_sequence = -1
    if last_event_id is not None:
        try:
            last_sequence = int(last_event_id)
        except ValueError:
            pass

    return EventSourceResponse(
        _event_generator(run_id, last_sequence, user),
        headers={"Cache-Control": "no-store"},
    )
