import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.candidates.schemas import ProposalInput, validate_proposal
from app.clients import workspace
from app.providers.base import ProviderResult


async def validate_and_register(
    db: AsyncSession,
    run_id: uuid.UUID,
    result: ProviderResult,
    manifest_paths: set[str],
    bearer_token: str,
) -> dict:
    """Validate provider result and register as workspace candidate.

    1. Build ProposalInput from ProviderResult
    2. Validate against manifest and security rules
    3. Register with workspace-service (idempotent via run_id + version)
    4. Return registration receipt
    """
    proposal = ProposalInput(
        summary=result.summary,
        changes=[
            {"path": c.path, "before": c.before, "after": c.after}
            for c in result.changes
        ],
    )

    validate_proposal(proposal, manifest_paths)

    changes_payload = [
        {"path": c.path, "before": c.before, "after": c.after}
        for c in proposal.changes
    ]

    receipt = await workspace.register_candidate(
        run_id=run_id,
        result_version=1,
        changes=changes_payload,
        bearer_token=bearer_token,
    )

    return receipt
