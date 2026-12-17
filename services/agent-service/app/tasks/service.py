import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.shared.errors import NotFoundError, StaleControlError, PermissionDeniedError
from app.shared.pagination import CursorPage, decode_cursor, encode_cursor
from app.tasks.models import (
    ControlLease,
    Task,
    TaskComment,
    TaskSpecification,
    TaskStatus,
)
from app.tasks.schemas import ControlAction


async def create_task(
    db: AsyncSession,
    team_id: uuid.UUID,
    project_id: uuid.UUID,
    workstream_id: uuid.UUID,
    owner_id: uuid.UUID,
    title: str,
    body: dict,
    acceptance_criteria: str,
) -> Task:
    task = Task(
        team_id=team_id,
        project_id=project_id,
        workstream_id=workstream_id,
        owner_id=owner_id,
        title=title,
    )
    db.add(task)
    await db.flush()

    spec = TaskSpecification(
        task_id=task.id,
        version=1,
        body=body,
        acceptance_criteria=acceptance_criteria,
        created_by=owner_id,
    )
    db.add(spec)
    await db.commit()
    await db.refresh(task)
    return task


async def get_task(db: AsyncSession, task_id: uuid.UUID) -> Task:
    result = await db.execute(select(Task).where(Task.id == task_id, Task.deleted_at.is_(None)))
    task = result.scalar_one_or_none()
    if task is None:
        raise NotFoundError(f"Task {task_id} not found")
    return task


async def delete_task(db: AsyncSession, task_id: uuid.UUID) -> None:
    from app.runs.models import Run, RunStatus

    result = await db.execute(
        select(Task).where(Task.id == task_id, Task.deleted_at.is_(None)).with_for_update()
    )
    task = result.scalar_one_or_none()
    if task is None:
        raise NotFoundError("Task not found")
    active = await db.execute(select(Run.id).where(
        Run.task_id == task_id,
        Run.status.in_([RunStatus.QUEUED, RunStatus.RUNNING, RunStatus.WAITING_FOR_INPUT]),
    ).limit(1))
    if active.scalar_one_or_none() is not None:
        raise StaleControlError("Cancel the active run before deleting this task")
    task.deleted_at = datetime.now(timezone.utc)
    await db.commit()


async def list_tasks(
    db: AsyncSession,
    team_id: uuid.UUID,
    project_id: uuid.UUID,
    workstream_id: uuid.UUID,
    cursor: str | None = None,
    limit: int = 20,
) -> CursorPage:
    query = (
        select(Task)
        .where(
            and_(
                Task.team_id == team_id,
                Task.project_id == project_id,
                Task.workstream_id == workstream_id,
                Task.deleted_at.is_(None),
            )
        )
        .order_by(Task.created_at.desc(), Task.id)
        .limit(limit + 1)
    )

    if cursor:
        cursor_id, cursor_dt = decode_cursor(cursor)
        query = query.where(
            (Task.created_at < cursor_dt)
            | (and_(Task.created_at == cursor_dt, Task.id > cursor_id))
        )

    result = await db.execute(query)
    items = list(result.scalars().all())

    next_cursor = None
    if len(items) > limit:
        items = items[:limit]
        last = items[-1]
        next_cursor = encode_cursor(last.id, last.created_at)

    return CursorPage(items=items, next_cursor=next_cursor)


async def update_task_status(
    db: AsyncSession, task_id: uuid.UUID, status: TaskStatus
) -> Task:
    task = await get_task(db, task_id)
    task.status = status
    await db.commit()
    await db.refresh(task)
    return task


async def create_specification(
    db: AsyncSession,
    task_id: uuid.UUID,
    created_by: uuid.UUID,
    body: dict,
    acceptance_criteria: str,
) -> TaskSpecification:
    await get_task(db, task_id)

    result = await db.execute(
        select(func.coalesce(func.max(TaskSpecification.version), 0)).where(
            TaskSpecification.task_id == task_id
        )
    )
    current_max = result.scalar_one()

    spec = TaskSpecification(
        task_id=task_id,
        version=current_max + 1,
        body=body,
        acceptance_criteria=acceptance_criteria,
        created_by=created_by,
    )
    db.add(spec)
    await db.commit()
    await db.refresh(spec)
    return spec


async def get_current_specification(
    db: AsyncSession, task_id: uuid.UUID
) -> TaskSpecification | None:
    result = await db.execute(
        select(TaskSpecification)
        .where(TaskSpecification.task_id == task_id)
        .order_by(TaskSpecification.version.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def create_comment(
    db: AsyncSession,
    task_id: uuid.UUID,
    author_id: uuid.UUID,
    body: str,
) -> TaskComment:
    await get_task(db, task_id)
    comment = TaskComment(task_id=task_id, author_id=author_id, body=body)
    db.add(comment)
    await db.commit()
    await db.refresh(comment)
    return comment


async def list_comments(
    db: AsyncSession, task_id: uuid.UUID
) -> list[TaskComment]:
    result = await db.execute(
        select(TaskComment)
        .where(TaskComment.task_id == task_id)
        .order_by(TaskComment.created_at.asc())
    )
    return list(result.scalars().all())


async def handle_control(
    db: AsyncSession,
    task_id: uuid.UUID,
    user_id: uuid.UUID,
    action: ControlAction,
) -> ControlLease:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expires = now + timedelta(seconds=settings.control_lease_seconds)

    result = await db.execute(
        select(ControlLease).where(ControlLease.task_id == task_id)
    )
    lease = result.scalar_one_or_none()

    if action.action == "acquire":
        if lease and lease.holder_id != user_id and lease.expires_at > now:
            raise StaleControlError("Control lease held by another user")
        if lease:
            lease.holder_id = user_id
            lease.version += 1
            lease.expires_at = expires
            lease.acquired_at = now
        else:
            lease = ControlLease(
                task_id=task_id,
                holder_id=user_id,
                version=1,
                expires_at=expires,
                acquired_at=now,
            )
            db.add(lease)

    elif action.action == "renew":
        if not lease or lease.holder_id != user_id:
            raise StaleControlError("Not the current lease holder")
        if action.expected_version and lease.version != action.expected_version:
            raise StaleControlError(
                f"Control version {action.expected_version} behind current {lease.version}"
            )
        lease.expires_at = expires

    elif action.action == "release":
        if not lease or lease.holder_id != user_id:
            raise StaleControlError("Not the current lease holder")
        await db.delete(lease)
        await db.commit()
        return ControlLease(
            task_id=task_id, holder_id=user_id, version=0,
            expires_at=now, acquired_at=now,
        )

    elif action.action == "transfer":
        if not lease or lease.holder_id != user_id:
            raise StaleControlError("Not the current lease holder")
        if not action.transfer_to:
            raise StaleControlError("transfer_to required for transfer")
        lease.holder_id = action.transfer_to
        lease.version += 1
        lease.expires_at = expires
        lease.acquired_at = now

    elif action.action == "takeover":
        if not lease:
            raise NotFoundError("No control lease to take over")
        if lease.expires_at > now:
            raise PermissionDeniedError("Cannot take over an active lease")
        lease.holder_id = user_id
        lease.version += 1
        lease.expires_at = expires
        lease.acquired_at = now

    await db.commit()
    await db.refresh(lease)
    return lease


async def get_control_lease(
    db: AsyncSession, task_id: uuid.UUID
) -> ControlLease | None:
    result = await db.execute(
        select(ControlLease).where(ControlLease.task_id == task_id)
    )
    return result.scalar_one_or_none()
