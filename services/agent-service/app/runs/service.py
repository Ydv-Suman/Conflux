import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.budgets.service import reserve as budget_reserve
from app.config import get_settings
from app.runs.models import InputManifest, Run, RunEvent, RunStatus
from app.shared.errors import DuplicateRunError, NotFoundError, StaleControlError
from app.shared.pagination import CursorPage, decode_cursor, encode_cursor
from app.tasks.models import ControlLease, Task, TaskSpecification


async def create_run(
    db: AsyncSession,
    task_id: uuid.UUID,
    team_id: uuid.UUID,
    initiator_id: uuid.UUID,
    specification_version: int,
    files: list[dict],
    prompt: str | None = None,
) -> Run:
    """Create a run after verifying control, spec, and budget."""
    settings = get_settings()
    now = datetime.now(timezone.utc)

    # Serialize run creation with deletion of this task.
    task_result = await db.execute(
        select(Task).where(Task.id == task_id, Task.deleted_at.is_(None)).with_for_update()
    )
    task = task_result.scalar_one_or_none()
    if task is None:
        raise NotFoundError("Task not found")

    # Verify spec version exists
    result = await db.execute(
        select(TaskSpecification).where(
            and_(
                TaskSpecification.task_id == task_id,
                TaskSpecification.version == specification_version,
            )
        )
    )
    if result.scalar_one_or_none() is None:
        raise NotFoundError(f"Specification version {specification_version} not found")

    # Verify control lease
    result = await db.execute(
        select(ControlLease).where(ControlLease.task_id == task_id)
    )
    lease = result.scalar_one_or_none()
    if not lease or lease.holder_id != initiator_id or lease.expires_at < now:
        raise StaleControlError("Must hold active control lease to start a run")

    # Check no active run
    result = await db.execute(
        select(Run).where(
            and_(
                Run.task_id == task_id,
                Run.status.in_([RunStatus.QUEUED, RunStatus.RUNNING, RunStatus.WAITING_FOR_INPUT]),
            )
        )
    )
    if result.scalar_one_or_none() is not None:
        raise DuplicateRunError("Task already has an active run")

    # Reserve budget
    await budget_reserve(db, task_id, team_id, settings.budget_per_run_micro_usd)

    deadline = now + timedelta(seconds=settings.run_deadline_seconds)
    run = Run(
        task_id=task_id,
        specification_version=specification_version,
        initiator_id=initiator_id,
        deadline=deadline,
    )
    db.add(run)
    await db.flush()

    # Store input manifest
    manifest = InputManifest(run_id=run.id, files=files)
    db.add(manifest)

    # Initial event
    event = RunEvent(
        run_id=run.id,
        sequence=0,
        event_type="status",
        payload={"status": "queued"},
    )
    db.add(event)
    db.add(RunEvent(
        run_id=run.id, sequence=1, event_type="user_message",
        payload={"text": prompt.strip() if prompt and prompt.strip() else task.title},
    ))

    await db.commit()
    await db.refresh(run)
    return run


async def get_run(db: AsyncSession, run_id: uuid.UUID) -> Run:
    result = await db.execute(select(Run).where(Run.id == run_id, Run.deleted_at.is_(None)))
    run = result.scalar_one_or_none()
    if run is None:
        raise NotFoundError(f"Run {run_id} not found")
    return run


async def delete_run(db: AsyncSession, run_id: uuid.UUID) -> None:
    result = await db.execute(
        select(Run).where(Run.id == run_id, Run.deleted_at.is_(None)).with_for_update()
    )
    run = result.scalar_one_or_none()
    if run is None:
        raise NotFoundError("Run not found")
    if run.status not in (RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.CANCELLED, RunStatus.TIMED_OUT):
        raise StaleControlError("Cancel the active run before deleting its history")
    # Retain usage records so removing history cannot reset the team's budget.
    run.deleted_at = datetime.now(timezone.utc)
    await db.commit()


async def list_runs(
    db: AsyncSession,
    task_id: uuid.UUID,
    cursor: str | None = None,
    limit: int = 20,
) -> CursorPage:
    query = (
        select(Run)
        .where(Run.task_id == task_id, Run.deleted_at.is_(None))
        .order_by(Run.created_at.desc(), Run.id)
        .limit(limit + 1)
    )
    if cursor:
        cursor_id, cursor_dt = decode_cursor(cursor)
        query = query.where(
            (Run.created_at < cursor_dt)
            | (and_(Run.created_at == cursor_dt, Run.id > cursor_id))
        )

    result = await db.execute(query)
    items = list(result.scalars().all())

    next_cursor = None
    if len(items) > limit:
        items = items[:limit]
        last = items[-1]
        next_cursor = encode_cursor(last.id, last.created_at)

    return CursorPage(items=items, next_cursor=next_cursor)


async def cancel_run(db: AsyncSession, run_id: uuid.UUID) -> Run:
    run = await get_run(db, run_id)
    if run.status in (RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.CANCELLED, RunStatus.TIMED_OUT):
        return run  # already terminal

    run.cancellation_intent = True
    if run.status == RunStatus.QUEUED:
        run.status = RunStatus.CANCELLED
        run.completed_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(run)
    return run


async def append_event(
    db: AsyncSession,
    run_id: uuid.UUID,
    event_type: str,
    payload: dict,
) -> RunEvent:
    """Append an event with the next sequence number."""
    from sqlalchemy import func

    result = await db.execute(
        select(func.coalesce(func.max(RunEvent.sequence), -1)).where(
            RunEvent.run_id == run_id
        )
    )
    next_seq = result.scalar_one() + 1

    event = RunEvent(
        run_id=run_id,
        sequence=next_seq,
        event_type=event_type,
        payload=payload,
    )
    db.add(event)
    await db.flush()
    return event


async def get_events(
    db: AsyncSession,
    run_id: uuid.UUID,
    after_sequence: int = -1,
    limit: int = 128,
) -> list[RunEvent]:
    result = await db.execute(
        select(RunEvent)
        .where(and_(RunEvent.run_id == run_id, RunEvent.sequence > after_sequence))
        .order_by(RunEvent.sequence.asc())
        .limit(limit)
    )
    return list(result.scalars().all())


async def get_manifest(db: AsyncSession, run_id: uuid.UUID) -> InputManifest | None:
    result = await db.execute(
        select(InputManifest).where(InputManifest.run_id == run_id)
    )
    return result.scalar_one_or_none()
