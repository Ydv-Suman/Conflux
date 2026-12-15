import uuid

import httpx

from app.config import get_settings

_ACCEPT_HEADER = "application/vnd.conflux+json;v=1.0"
_TIMEOUT = 3.0


def _client() -> httpx.AsyncClient:
    settings = get_settings()
    return httpx.AsyncClient(
        base_url=settings.collaboration_api_url,
        timeout=_TIMEOUT,
        headers={"Accept": _ACCEPT_HEADER},
    )


async def capture_files(
    project_id: uuid.UUID,
    workstream_id: uuid.UUID,
    file_paths: list[str],
    bearer_token: str,
) -> dict | None:
    """Request a consistent capture of selected files from collaboration state.

    Returns capture receipt with file contents, hashes, and document versions.
    Used in later stages for shared capture; Stage 1 uses client-supplied inputs.
    """
    async with _client() as client:
        resp = await client.post(
            f"/api/projects/{project_id}/workstreams/{workstream_id}/captures",
            json={"paths": file_paths},
            headers={"Authorization": f"Bearer {bearer_token}"},
        )
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return resp.json()
