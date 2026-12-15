import uuid

import httpx

from app.config import get_settings

_ACCEPT_HEADER = "application/vnd.conflux+json;v=1.0"
_TIMEOUT = 3.0


def _client() -> httpx.AsyncClient:
    settings = get_settings()
    return httpx.AsyncClient(
        base_url=settings.workspace_api_url,
        timeout=_TIMEOUT,
        headers={"Accept": _ACCEPT_HEADER},
    )


async def validate_scope(
    team_id: uuid.UUID,
    project_id: uuid.UUID,
    workstream_id: uuid.UUID,
    bearer_token: str,
) -> bool:
    """Verify project/workstream exists and belongs to team."""
    async with _client() as client:
        resp = await client.get(
            f"/api/projects/{project_id}",
            headers={"Authorization": f"Bearer {bearer_token}"},
        )
        if resp.status_code == 404:
            return False
        resp.raise_for_status()
        data = resp.json()
        return (
            str(data.get("teamId")) == str(team_id)
            and str(workstream_id) in [str(w.get("id")) for w in data.get("workstreams", [])]
        )


async def register_candidate(
    run_id: uuid.UUID,
    result_version: int,
    changes: list[dict],
    bearer_token: str,
) -> dict:
    """Register an immutable candidate with workspace-service.

    Uses (run_id, result_version) as the idempotent command identity.
    """
    async with _client() as client:
        resp = await client.post(
            "/api/candidates",
            json={
                "runId": str(run_id),
                "resultVersion": result_version,
                "changes": changes,
            },
            headers={
                "Authorization": f"Bearer {bearer_token}",
                "Idempotency-Key": f"{run_id}:{result_version}",
            },
        )
        resp.raise_for_status()
        return resp.json()


async def get_candidate(candidate_id: uuid.UUID, bearer_token: str) -> dict | None:
    """Retrieve a registered candidate."""
    async with _client() as client:
        resp = await client.get(
            f"/api/candidates/{candidate_id}",
            headers={"Authorization": f"Bearer {bearer_token}"},
        )
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return resp.json()
