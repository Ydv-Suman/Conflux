"""Conversation, message, and share-preview endpoints."""
import uuid

from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.auth.grpc_client import verify_membership
from app.auth.jwt import AuthenticatedUser
from app.conversations import service
from app.conversations.models import ConversationVisibility
from app.conversations.schemas import (
    ConversationResponse, CreateConversationRequest, CreateMessageRequest,
    MessageResponse, SharePreviewRequest, SharePreviewResponse,
)
from app.database import get_db
from app.shared.errors import PermissionDeniedError, ValidationError
from app.shared.pagination import CursorPage

router = APIRouter(tags=["Conversations"])


# --- Conversations ---


@router.post("/v1/conversations", status_code=201, response_model=ConversationResponse)
async def create_conversation(
    body: CreateConversationRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await verify_membership(body.team_id, user.user_id)
    request.state.user_id = user.user_id
    conv = await service.create_conversation(
        db, body.assistant_id, body.team_id, user.user_id,
        body.workstream_id, body.visibility,
    )
    return ConversationResponse.model_validate(conv)


@router.get("/v1/conversations", response_model=CursorPage)
async def list_conversations(
    assistant_id: uuid.UUID = Query(),
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Verify membership via assistant's team
    from app.assistants.service import get_assistant
    assistant = await get_assistant(db, assistant_id)
    await verify_membership(assistant.team_id, user.user_id)

    page = await service.list_conversations(db, assistant_id, user.user_id, cursor, limit)
    return CursorPage(
        items=[ConversationResponse.model_validate(c) for c in page.items],
        next_cursor=page.next_cursor,
    )


@router.get("/v1/conversations/{conversation_id}", response_model=ConversationResponse)
async def get_conversation(
    conversation_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    conv = await service.get_conversation(db, conversation_id)
    await verify_membership(conv.team_id, user.user_id)
    _check_conversation_access(conv, user)
    return ConversationResponse.model_validate(conv)


@router.delete("/v1/conversations/{conversation_id}", response_model=ConversationResponse)
async def delete_conversation(
    conversation_id: uuid.UUID,
    request: Request,
    if_match: str = Header(alias="If-Match"),
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Tombstone a conversation. Requires If-Match version header."""
    try:
        expected_version = int(if_match)
    except ValueError:
        raise ValidationError("If-Match must be an integer version", details={})

    request.state.user_id = user.user_id
    conv = await service.get_conversation(db, conversation_id)
    await verify_membership(conv.team_id, user.user_id)

    conv = await service.delete_conversation(db, conversation_id, user.user_id, expected_version)
    return ConversationResponse.model_validate(conv)


@router.post("/v1/conversations/{conversation_id}/purge", status_code=204)
async def purge_conversation(
    conversation_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Durable content purge for a tombstoned conversation."""
    conv = await service.get_conversation(db, conversation_id)
    await verify_membership(conv.team_id, user.user_id)
    if conv.created_by != user.user_id:
        raise PermissionDeniedError("Not found")
    await service.purge_tombstoned(db, conversation_id)


# --- Messages ---


@router.post(
    "/v1/conversations/{conversation_id}/messages",
    status_code=201, response_model=MessageResponse,
)
async def create_message(
    conversation_id: uuid.UUID,
    body: CreateMessageRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    conv = await service.get_conversation(db, conversation_id)
    await verify_membership(conv.team_id, user.user_id)
    _check_conversation_access(conv, user)
    request.state.user_id = user.user_id

    msg = await service.append_message(db, conversation_id, user.user_id, body.role, body.body)
    return MessageResponse.model_validate(msg)


@router.get(
    "/v1/conversations/{conversation_id}/messages",
    response_model=CursorPage,
)
async def list_messages(
    conversation_id: uuid.UUID,
    cursor: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    conv = await service.get_conversation(db, conversation_id)
    await verify_membership(conv.team_id, user.user_id)
    _check_conversation_access(conv, user)

    page = await service.list_messages(db, conversation_id, cursor, limit)
    return CursorPage(
        items=[MessageResponse.model_validate(m) for m in page.items],
        next_cursor=page.next_cursor,
    )


# --- Share Previews ---


@router.post(
    "/v1/conversations/{conversation_id}/share-preview",
    status_code=201, response_model=SharePreviewResponse,
)
async def create_share_preview(
    conversation_id: uuid.UUID,
    body: SharePreviewRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    conv = await service.get_conversation(db, conversation_id)
    await verify_membership(conv.team_id, user.user_id)
    request.state.user_id = user.user_id

    preview = await service.create_share_preview(
        db, conversation_id, user.user_id, body.selected_message_ids,
    )
    return SharePreviewResponse.model_validate(preview)


@router.get("/v1/share-previews/{preview_id}", response_model=SharePreviewResponse)
async def get_share_preview(
    preview_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    preview = await service.get_share_preview(db, preview_id)
    # Verify via conversation's team
    conv = await service.get_conversation(db, preview.conversation_id)
    await verify_membership(conv.team_id, user.user_id)
    return SharePreviewResponse.model_validate(preview)


def _check_conversation_access(conv, user: AuthenticatedUser):
    """Private conversations visible only to creator."""
    if conv.visibility == ConversationVisibility.PRIVATE and conv.created_by != user.user_id:
        raise PermissionDeniedError("Not found")
