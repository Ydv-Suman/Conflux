"""Codex provider adapter.

This is a scaffold for the Codex CLI integration. The actual provider
API calls will be implemented once provider contracts are finalized.
For now, it implements the ProviderAdapter protocol with placeholder logic
that can drive the full run lifecycle end-to-end.
"""
import uuid
from typing import AsyncIterator

from app.providers.base import (
    FileChange,
    ProviderEvent,
    ProviderResult,
    RunContext,
)

# Track active runs for cancellation
_active_runs: dict[str, bool] = {}


async def start(context: RunContext) -> AsyncIterator[ProviderEvent]:
    """Start a Codex run.

    TODO: Replace with actual Codex CLI/API integration.
    Current implementation yields scaffold events for lifecycle testing.
    """
    run_ref = str(context.run_id)
    _active_runs[run_ref] = True

    yield ProviderEvent(
        event_type="status",
        payload={"status": "running", "message": "Codex run started"},
    )

    yield ProviderEvent(
        event_type="progress",
        payload={"message": f"Analyzing {len(context.files)} files"},
    )

    if not _active_runs.get(run_ref, False):
        yield ProviderEvent(
            event_type="status",
            payload={"status": "cancelled"},
        )
        return

    yield ProviderEvent(
        event_type="progress",
        payload={"message": "Generating proposal"},
    )

    yield ProviderEvent(
        event_type="status",
        payload={"status": "completed"},
    )


async def cancel(run_ref: str) -> None:
    _active_runs[run_ref] = False


async def collect(run_ref: str) -> ProviderResult | None:
    """Collect result.

    TODO: Replace with actual result collection from Codex.
    Returns None if run was cancelled or no result available.
    """
    if not _active_runs.get(run_ref, True):
        return None

    _active_runs.pop(run_ref, None)
    return ProviderResult(
        summary="Scaffold result — replace with actual Codex output",
        changes=[],
        usage_micro_usd=0,
        provider="codex",
    )
