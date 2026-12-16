"""Worker executor — claims queued runs, dispatches to provider, persists results.

Uses DB-based leases with fencing generations so a stale worker cannot
publish results after another worker takes over.
"""
import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, and_, update, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.budgets.service import record_usage, release as budget_release
from app.config import get_settings
from app.database import async_session
from app.assistants.models import Assistant, AssistantType
from app.shared.credentials import decrypt
from app.providers.base import RunContext
from app.providers import codex as codex_provider
from app.runs.models import InputManifest, Run, RunEvent, RunStatus
from app.tasks.models import Task, TaskSpecification

logger = logging.getLogger(__name__)


async def claim_run(db: AsyncSession, worker_id: str) -> Run | None:
    """Try to claim one queued run with a lease."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    lease_expires = now + timedelta(seconds=settings.worker_lease_seconds)

    result = await db.execute(
        select(Run)
        .where(
            and_(
                Run.status == RunStatus.QUEUED,
                Run.cancellation_intent == False,  # noqa: E712
            )
        )
        .order_by(Run.created_at.asc())
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    run = result.scalar_one_or_none()
    if run is None:
        return None

    run.status = RunStatus.RUNNING
    run.claimed_by = worker_id
    run.lease_generation += 1
    run.lease_expires_at = lease_expires
    await db.commit()
    await db.refresh(run)
    return run


async def _build_context(db: AsyncSession, run: Run) -> RunContext:
    """Build the context package for a provider run."""
    task_result = await db.execute(select(Task).where(Task.id == run.task_id))
    task = task_result.scalar_one()

    spec_result = await db.execute(
        select(TaskSpecification).where(
            and_(
                TaskSpecification.task_id == run.task_id,
                TaskSpecification.version == run.specification_version,
            )
        )
    )
    spec = spec_result.scalar_one()

    manifest_result = await db.execute(
        select(InputManifest).where(InputManifest.run_id == run.id)
    )
    manifest = manifest_result.scalar_one()

    assistant_result = await db.execute(select(Assistant).where(
        Assistant.team_id == task.team_id, Assistant.type == AssistantType.SHARED,
    ))
    assistant = assistant_result.scalar_one_or_none()
    if assistant is None or not assistant.configuration.get("provider"):
        raise RuntimeError("Configure the shared agent before starting a task.")
    config = assistant.configuration
    encrypted_key = config.get("api_key_encrypted")
    if not encrypted_key:
        raise RuntimeError("The shared agent needs a team API key. Ask an admin or lead to configure it.")
    try:
        api_key = decrypt(encrypted_key)
    except Exception:
        raise RuntimeError("The shared API key could not be loaded. Ask an admin to re-save it.") from None

    # Conversation history is scoped to this task, never a user's last CLI session.
    history_result = await db.execute(
        select(RunEvent).join(Run, Run.id == RunEvent.run_id).where(
            Run.task_id == task.id, Run.deleted_at.is_(None),
            RunEvent.event_type.in_(["user_message", "assistant_message"]),
        ).order_by(RunEvent.created_at.desc(), RunEvent.sequence.desc()).limit(40)
    )
    messages = [{"role": "user" if event.event_type == "user_message" else "assistant",
                 "content": str(event.payload.get("text", ""))[:16000]}
                for event in reversed(history_result.scalars().all())]
    return RunContext(
        run_id=run.id,
        task_title=task.title,
        specification_body=spec.body,
        acceptance_criteria=spec.acceptance_criteria,
        files=manifest.files,
        provider=config["provider"], api_key=api_key, model=config.get("model"),
        messages=messages,
        timeout_seconds=max(1, (run.deadline - datetime.now(timezone.utc)).total_seconds()),
    )


async def _append_event(db: AsyncSession, run_id: uuid.UUID, seq: int, event_type: str, payload: dict) -> int:
    event = RunEvent(run_id=run_id, sequence=seq, event_type=event_type, payload=payload)
    db.add(event)
    await db.flush()
    return seq + 1


async def _check_fencing(db: AsyncSession, run_id: uuid.UUID, worker_id: str, generation: int) -> bool:
    """Return True if this worker still holds the lease."""
    result = await db.execute(select(Run).where(Run.id == run_id))
    run = result.scalar_one_or_none()
    if run is None:
        return False
    return run.claimed_by == worker_id and run.lease_generation == generation


async def _renew_lease(db: AsyncSession, run_id: uuid.UUID, worker_id: str, generation: int) -> bool:
    """Extend lease if still valid."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    result = await db.execute(
        update(Run)
        .where(
            and_(
                Run.id == run_id,
                Run.claimed_by == worker_id,
                Run.lease_generation == generation,
            )
        )
        .values(lease_expires_at=now + timedelta(seconds=settings.worker_lease_seconds))
        .returning(Run.id)
    )
    updated = result.scalar_one_or_none()
    await db.commit()
    return updated is not None


async def execute_run(run: Run, worker_id: str) -> None:
    """Execute a claimed run end-to-end."""
    generation = run.lease_generation
    run_id = run.id
    seq = 2  # queued + user message

    async with async_session() as db:
        try:
            # Claiming uses a separate session that has already closed. Load the
            # current row into this session before refreshing or modifying it.
            run = await db.get(Run, run_id)
            if (run is None or run.claimed_by != worker_id
                    or run.lease_generation != generation or run.status != RunStatus.RUNNING):
                return
            sequence_result = await db.execute(select(func.coalesce(func.max(RunEvent.sequence), -1)).where(RunEvent.run_id == run_id))
            seq = sequence_result.scalar_one() + 1
            # Check for cancellation before dispatch
            if run.cancellation_intent:
                run.status = RunStatus.CANCELLED
                run.completed_at = datetime.now(timezone.utc)
                await db.merge(run)
                await db.commit()
                return

            # Set dispatch marker (pre-dispatch → safe to requeue on restart)
            await db.execute(
                update(Run).where(Run.id == run.id).values(dispatch_marker=True)
            )
            await db.commit()

            context = await _build_context(db, run)

            seq = await _append_event(db, run.id, seq, "status", {"status": "running"})
            await db.commit()

            # Stream from provider
            async for event in codex_provider.start(context):
                if not await _check_fencing(db, run.id, worker_id, generation):
                    logger.warning("Lost lease for run %s", run.id)
                    await codex_provider.cancel(str(run.id))
                    return

                # Check cancellation
                await db.refresh(run)
                if run.cancellation_intent:
                    await codex_provider.cancel(str(run.id))
                    seq = await _append_event(db, run.id, seq, "terminal", {"final_status": "cancelled"})
                    run.status = RunStatus.CANCELLED
                    run.completed_at = datetime.now(timezone.utc)
                    await db.commit()
                    return

                if event.event_type != "heartbeat":
                    seq = await _append_event(db, run.id, seq, event.event_type, event.payload)
                await db.commit()

                # Renew lease periodically
                await _renew_lease(db, run.id, worker_id, generation)

            # Provider responses are persisted as assistant_message events.
            # A successful CLI turn is a response, not a fabricated code proposal.
            run.status = RunStatus.COMPLETED

            run.completed_at = datetime.now(timezone.utc)
            await db.merge(run)

            # Terminal event
            await _append_event(db, run.id, seq, "terminal", {"final_status": run.status.value})
            await db.commit()

        except Exception as exc:
            logger.exception("Run %s failed: %s", run_id, exc)
            await db.rollback()
            async with async_session() as err_db:
                err_run = await err_db.get(Run, run_id)
                if err_run and err_run.claimed_by == worker_id and err_run.lease_generation == generation:
                    err_run.status = RunStatus.TIMED_OUT if isinstance(exc, TimeoutError) else RunStatus.FAILED
                    err_run.completed_at = datetime.now(timezone.utc)
                    fail_event = RunEvent(
                        run_id=run_id,
                        sequence=seq,
                        event_type="terminal",
                        payload={"final_status": err_run.status.value, "error": str(exc) or "Agent turn timed out."},
                    )
                    err_db.add(fail_event)
                    await err_db.commit()
        finally:
            await codex_provider.cancel(str(run_id))
