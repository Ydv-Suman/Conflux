import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.auth.grpc_client import verify_membership
from app.auth.jwt import AuthenticatedUser
from app.database import get_db
from app.runs import service
from app.runs.schemas import CreateRunRequest, RunEventResponse, RunResponse
from app.shared.errors import PermissionDeniedError
from app.shared.pagination import CursorPage
from app.tasks.service import get_task

router = APIRouter(tags=["Runs"])


@router.post("/v1/tasks/{task_id}/runs", status_code=201, response_model=RunResponse)
async def create_run(
    task_id: uuid.UUID,
    body: CreateRunRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    task = await get_task(db, task_id)
    await verify_membership(task.team_id, user.user_id)
    request.state.user_id = user.user_id

    run = await service.create_run(
        db=db,
        task_id=task_id,
        team_id=task.team_id,
        initiator_id=user.user_id,
        specification_version=body.specification_version,
        files=body.files,
        prompt=body.prompt,
    )
    return RunResponse.model_validate(run)


@router.get("/v1/tasks/{task_id}/runs", response_model=CursorPage)
async def list_runs(
    task_id: uuid.UUID,
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    task = await get_task(db, task_id)
    await verify_membership(task.team_id, user.user_id)
    page = await service.list_runs(db, task_id, cursor, limit)
    return CursorPage(
        items=[RunResponse.model_validate(r) for r in page.items],
        next_cursor=page.next_cursor,
    )


@router.get("/v1/runs/{run_id}", response_model=RunResponse)
async def get_run(
    run_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    run = await service.get_run(db, run_id)
    task = await get_task(db, run.task_id)
    await verify_membership(task.team_id, user.user_id)
    return RunResponse.model_validate(run)


@router.post("/v1/runs/{run_id}/cancel", response_model=RunResponse)
async def cancel_run(
    run_id: uuid.UUID,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    run = await service.get_run(db, run_id)
    task = await get_task(db, run.task_id)
    await verify_membership(task.team_id, user.user_id)
    request.state.user_id = user.user_id
    run = await service.cancel_run(db, run_id)
    return RunResponse.model_validate(run)


@router.get("/v1/runs/{run_id}/events", response_model=list[RunEventResponse])
async def get_events_rest(
    run_id: uuid.UUID,
    after_sequence: int = Query(default=-1, ge=-1),
    limit: int = Query(default=128, ge=1, le=128),
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """REST fallback for events. SSE endpoint is at /v1/runs/{run_id}/stream."""
    run = await service.get_run(db, run_id)
    task = await get_task(db, run.task_id)
    await verify_membership(task.team_id, user.user_id)
    events = await service.get_events(db, run_id, after_sequence, limit)
    return [RunEventResponse.model_validate(e) for e in events]


@router.delete("/v1/runs/{run_id}", status_code=204)
async def delete_run(
    run_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    run = await service.get_run(db, run_id)
    task = await get_task(db, run.task_id)
    membership = await verify_membership(task.team_id, user.user_id)
    if membership.role not in ("ADMIN", "TEAM_LEAD"):
        raise PermissionDeniedError("Only admins and team leads can delete run history")
    await service.delete_run(db, run_id)
