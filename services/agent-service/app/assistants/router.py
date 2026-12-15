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
    return assistant.configuration


@router.post("/v1/assistants/{assistant_id}/configuration", response_model=AssistantResponse)
async def update_configuration(
    assistant_id: uuid.UUID,
    body: UpdateConfigurationRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    assistant = await service.get_assistant(db, assistant_id)
    await verify_membership(assistant.team_id, user.user_id)
    _check_config_access(assistant, user)
    updated = await service.update_configuration(db, assistant_id, body.configuration)
    return AssistantResponse.model_validate(updated)


def _check_config_access(assistant, user: AuthenticatedUser):
    """Personal config: owner only. Shared config: any member (admin check deferred)."""
    if assistant.type == AssistantType.PERSONAL and assistant.user_id != user.user_id:
        raise PermissionDeniedError("Not found")
