"""Assistant identity and configuration endpoints."""
import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.auth.grpc_client import verify_membership
from app.auth.jwt import AuthenticatedUser
from app.database import get_db
from app.assistants import service
from app.assistants.models import AssistantType
from app.assistants.schemas import AssistantResponse, UpdateConfigurationRequest
from app.shared.errors import PermissionDeniedError

router = APIRouter(tags=["Assistants"])


@router.get("/v1/assistants", response_model=list[AssistantResponse])
async def list_assistants(
    team_id: uuid.UUID = Query(),
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Resolve personal and shared assistant identities for this user+team."""
    await verify_membership(team_id, user.user_id)
    assistants = await service.resolve_assistants(db, team_id, user.user_id)
    return [AssistantResponse.model_validate(a) for a in assistants]


@router.get("/v1/assistants/{assistant_id}", response_model=AssistantResponse)
async def get_assistant(
    assistant_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    assistant = await service.get_assistant(db, assistant_id)
    await verify_membership(assistant.team_id, user.user_id)
    # Personal assistant only visible to owner
    if assistant.type == AssistantType.PERSONAL and assistant.user_id != user.user_id:
        raise PermissionDeniedError("Not found")
    return AssistantResponse.model_validate(assistant)


@router.get("/v1/assistants/{assistant_id}/configuration")
async def get_configuration(
    assistant_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    assistant = await service.get_assistant(db, assistant_id)
    await verify_membership(assistant.team_id, user.user_id)
    _check_config_access(assistant, user)
    return service.safe_configuration(assistant)


@router.post("/v1/assistants/{assistant_id}/configuration", response_model=AssistantResponse)
async def update_configuration(
    assistant_id: uuid.UUID,
    body: UpdateConfigurationRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    assistant = await service.get_assistant(db, assistant_id)
    membership = await verify_membership(assistant.team_id, user.user_id)
    _check_config_write(assistant, user, membership)
    updated = await service.update_configuration(db, assistant_id, body.configuration)
    return AssistantResponse.model_validate(updated)


@router.get("/v1/assistants/{assistant_id}/key")
async def get_assistant_key(
    assistant_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return the decrypted API key for CLI session use. Any team member can fetch."""
    assistant = await service.get_assistant(db, assistant_id)
    await verify_membership(assistant.team_id, user.user_id)
    _check_config_access(assistant, user)
    encrypted = assistant.configuration.get("api_key_encrypted")
    if not encrypted:
        return {"key": None}
    from app.shared.credentials import decrypt
    return {"key": decrypt(encrypted)}


@router.delete("/v1/assistants/{assistant_id}", status_code=204)
async def delete_assistant(
    assistant_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    assistant = await service.get_assistant(db, assistant_id)
    membership = await verify_membership(assistant.team_id, user.user_id)
    _check_config_write(assistant, user, membership)
    await service.delete_assistant(db, assistant_id)


def _check_config_access(assistant, user: AuthenticatedUser):
    """Read access: personal → owner only, shared → any team member."""
    if assistant.type == AssistantType.PERSONAL and assistant.user_id != user.user_id:
        raise PermissionDeniedError("Not found")


def _check_config_write(assistant, user: AuthenticatedUser, membership):
    """Write access: personal → owner only, shared → admin/lead only."""
    if assistant.type == AssistantType.PERSONAL:
        if assistant.user_id != user.user_id:
            raise PermissionDeniedError("Not found")
    elif assistant.type == AssistantType.SHARED:
        if membership.role not in ("ADMIN", "TEAM_LEAD"):
            raise PermissionDeniedError("Only admins and team leads can configure the shared agent")
