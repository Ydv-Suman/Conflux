import uuid
from datetime import date, datetime, timezone

from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.budgets.models import BudgetReservation, BudgetUsage, ReservationStatus
from app.config import get_settings
from app.shared.errors import BudgetExhaustedError


async def get_team_daily_usage(
    db: AsyncSession, team_id: uuid.UUID, day: date | None = None,
) -> int:
    """Sum of all reserved+spent amounts for a team on a UTC day (micro-USD)."""
    if day is None:
        day = datetime.now(timezone.utc).date()

    result = await db.execute(
        select(func.coalesce(func.sum(BudgetReservation.amount_micro_usd), 0)).where(
            and_(
                BudgetReservation.team_id == team_id,
                BudgetReservation.status.in_([
                    ReservationStatus.RESERVED,
                    ReservationStatus.SPENT,
                ]),
                func.date(BudgetReservation.created_at) == day,
            )
        )
    )
    return result.scalar_one()


async def get_task_usage(db: AsyncSession, task_id: uuid.UUID) -> int:
    """Sum of all reserved+spent amounts for a task (micro-USD)."""
    result = await db.execute(
        select(func.coalesce(func.sum(BudgetReservation.amount_micro_usd), 0)).where(
            and_(
                BudgetReservation.task_id == task_id,
                BudgetReservation.status.in_([
                    ReservationStatus.RESERVED,
                    ReservationStatus.SPENT,
                ]),
            )
        )
    )
    return result.scalar_one()


async def reserve(
    db: AsyncSession,
    task_id: uuid.UUID,
    team_id: uuid.UUID,
    amount_micro_usd: int,
) -> BudgetReservation:
    """Atomically reserve budget. Raises BudgetExhaustedError if limits exceeded."""
    settings = get_settings()

    team_usage = await get_team_daily_usage(db, team_id)
    if team_usage + amount_micro_usd > settings.budget_per_team_day_micro_usd:
        raise BudgetExhaustedError(
            f"Team daily budget would exceed ${settings.budget_per_team_day_micro_usd / 1_000_000:.2f}"
        )

    task_usage = await get_task_usage(db, task_id)
    if task_usage + amount_micro_usd > settings.budget_per_task_micro_usd:
        raise BudgetExhaustedError(
            f"Task budget would exceed ${settings.budget_per_task_micro_usd / 1_000_000:.2f}"
        )

    if amount_micro_usd > settings.budget_per_run_micro_usd:
        raise BudgetExhaustedError(
            f"Run budget would exceed ${settings.budget_per_run_micro_usd / 1_000_000:.2f}"
        )

    reservation = BudgetReservation(
        task_id=task_id,
        team_id=team_id,
        amount_micro_usd=amount_micro_usd,
    )
    db.add(reservation)
    await db.flush()
    return reservation


async def release(
    db: AsyncSession,
    reservation_id: uuid.UUID,
    actual_micro_usd: int | None = None,
) -> None:
    """Release unused reservation or mark as spent with actual amount."""
    result = await db.execute(
        select(BudgetReservation).where(BudgetReservation.id == reservation_id)
    )
    reservation = result.scalar_one_or_none()
    if not reservation:
        return

    if actual_micro_usd is not None:
        reservation.amount_micro_usd = actual_micro_usd
        reservation.status = ReservationStatus.SPENT
    else:
        reservation.status = ReservationStatus.RELEASED

    await db.flush()


async def record_usage(
    db: AsyncSession,
    run_id: uuid.UUID,
    measured_micro_usd: int,
    provider: str,
) -> BudgetUsage:
    usage = BudgetUsage(
        run_id=run_id,
        measured_micro_usd=measured_micro_usd,
        provider=provider,
    )
    db.add(usage)
    await db.flush()
    return usage
