import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.auth.dependencies import get_current_user
from app.auth.grpc_client import verify_membership
from app.auth.jwt import AuthenticatedUser
from app.database import get_db
from app.shared.errors import PermissionDeniedError
from app.shared.pagination import CursorPage
from app.tasks import service
from app.tasks.schemas import (
    CommentResponse,
    ControlAction,
    ControlLeaseResponse,
    CreateCommentRequest,
    CreateSpecificationRequest,
    CreateTaskRequest,
    SpecificationResponse,
    TaskResponse,
    UpdateTaskStatusRequest,
)

router = APIRouter(prefix="/v1/tasks", tags=["Tasks"])


@router.get("/{task_id}/messages")
async def task_messages(
    task_id: uuid.UUID,
    through_run_id: uuid.UUID = Query(),
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.runs.models import Run, RunEvent
    from app.runs.schemas import RunEventResponse
    from app.shared.errors import NotFoundError

    task = await service.get_task(db, task_id)
    await verify_membership(task.team_id, user.user_id)
    anchor = await db.get(Run, through_run_id)
    if anchor is None or anchor.task_id != task_id or anchor.deleted_at is not None:
        raise NotFoundError("Run not found")
    result = await db.execute(select(RunEvent).join(Run, Run.id == RunEvent.run_id).where(
        Run.task_id == task_id, Run.deleted_at.is_(None), Run.created_at <= anchor.created_at,
        RunEvent.event_type.in_(["user_message", "assistant_message"]),
    ).order_by(RunEvent.created_at.desc(), RunEvent.sequence.desc()).limit(40))
    return [RunEventResponse.model_validate(event) for event in reversed(result.scalars().all())]


@router.delete("/{task_id}", status_code=204)
async def delete_task(
    task_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    task = await service.get_task(db, task_id)
    membership = await verify_membership(task.team_id, user.user_id)
    if membership.role not in ("ADMIN", "TEAM_LEAD"):
        raise PermissionDeniedError("Only admins and team leads can delete tasks")
    await service.delete_task(db, task_id)


@router.post("", status_code=201, response_model=TaskResponse)
async def create_task(
    body: CreateTaskRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    membership = await verify_membership(body.team_id, user.user_id)
    if "EDIT_DOCUMENT" not in membership.capabilities:
        raise PermissionDeniedError("Missing required capability")

    request.state.user_id = user.user_id

    # If creating from a share preview, merge snapshot into spec body
    spec_body = body.body
    if body.share_preview_id:
        from app.conversations.service import consume_preview
        preview = await consume_preview(db, body.share_preview_id)
        spec_body = {**spec_body, "shared_context": preview.content_snapshot}

    task = await service.create_task(
        db=db,
        team_id=body.team_id,
        project_id=body.project_id,
        workstream_id=body.workstream_id,
        owner_id=user.user_id,
        title=body.title,
        body=spec_body,
        acceptance_criteria=body.acceptance_criteria,
    )
    spec = await service.get_current_specification(db, task.id)
    return TaskResponse(
        id=task.id,
        team_id=task.team_id,
        project_id=task.project_id,
        workstream_id=task.workstream_id,
        owner_id=task.owner_id,
        title=task.title,
        status=task.status,
        current_specification_version=spec.version if spec else None,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


@router.get("", response_model=CursorPage)
async def list_tasks(
    team_id: uuid.UUID = Query(),
    project_id: uuid.UUID = Query(),
    workstream_id: uuid.UUID = Query(),
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await verify_membership(team_id, user.user_id)
    page = await service.list_tasks(db, team_id, project_id, workstream_id, cursor, limit)
    tasks = []
    for t in page.items:
        spec = await service.get_current_specification(db, t.id)
        lease = await service.get_control_lease(db, t.id)
        tasks.append(TaskResponse(
            id=t.id,
            team_id=t.team_id,
            project_id=t.project_id,
            workstream_id=t.workstream_id,
            owner_id=t.owner_id,
            title=t.title,
            status=t.status,
            current_specification_version=spec.version if spec else None,
            control_holder_id=lease.holder_id if lease else None,
            created_at=t.created_at,
            updated_at=t.updated_at,
        ))
    return CursorPage(items=tasks, next_cursor=page.next_cursor)


@router.get("/{task_id}", response_model=TaskResponse)
async def get_task(
    task_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    task = await service.get_task(db, task_id)
    await verify_membership(task.team_id, user.user_id)
    spec = await service.get_current_specification(db, task_id)
    lease = await service.get_control_lease(db, task_id)
    return TaskResponse(
        id=task.id,
        team_id=task.team_id,
        project_id=task.project_id,
        workstream_id=task.workstream_id,
        owner_id=task.owner_id,
        title=task.title,
        status=task.status,
        current_specification_version=spec.version if spec else None,
        control_holder_id=lease.holder_id if lease else None,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


@router.patch("/{task_id}/status", response_model=TaskResponse)
async def update_status(
    task_id: uuid.UUID,
    body: UpdateTaskStatusRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    task = await service.get_task(db, task_id)
    await verify_membership(task.team_id, user.user_id)
    task = await service.update_task_status(db, task_id, body.status)
    return TaskResponse.model_validate(task)


@router.post("/{task_id}/specifications", status_code=201, response_model=SpecificationResponse)
async def create_specification(
    task_id: uuid.UUID,
    body: CreateSpecificationRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    task = await service.get_task(db, task_id)
    await verify_membership(task.team_id, user.user_id)
    request.state.user_id = user.user_id
    spec = await service.create_specification(
        db, task_id, user.user_id, body.body, body.acceptance_criteria,
    )
    return SpecificationResponse.model_validate(spec)


@router.post("/{task_id}/comments", status_code=201, response_model=CommentResponse)
async def create_comment(
    task_id: uuid.UUID,
    body: CreateCommentRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    task = await service.get_task(db, task_id)
    await verify_membership(task.team_id, user.user_id)
    request.state.user_id = user.user_id
    comment = await service.create_comment(db, task_id, user.user_id, body.body)
    return CommentResponse.model_validate(comment)


@router.get("/{task_id}/comments", response_model=list[CommentResponse])
async def list_comments(
    task_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    task = await service.get_task(db, task_id)
    await verify_membership(task.team_id, user.user_id)
    comments = await service.list_comments(db, task_id)
    return [CommentResponse.model_validate(c) for c in comments]


@router.post("/{task_id}/control", response_model=ControlLeaseResponse)
async def control(
    task_id: uuid.UUID,
    body: ControlAction,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    task = await service.get_task(db, task_id)
    await verify_membership(task.team_id, user.user_id)
    request.state.user_id = user.user_id
    lease = await service.handle_control(db, task_id, user.user_id, body)
    return ControlLeaseResponse.model_validate(lease)
