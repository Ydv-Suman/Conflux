"""Conversation, message, and share-preview service layer."""
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistants.models import Assistant, AssistantType
from app.config import get_settings
from app.conversations.models import (
    Conversation, ConversationStatus, ConversationVisibility,
    Message, MessageRole, SharePreview,
)
from app.shared.errors import (
    ExpiredInputError, NotFoundError, PermissionDeniedError, ValidationError,
)
from app.shared.pagination import CursorPage, decode_cursor, encode_cursor


# --- Conversations ---


async def create_conversation(
    db: AsyncSession,
    assistant_id: uuid.UUID,
    team_id: uuid.UUID,
    created_by: uuid.UUID,
    workstream_id: uuid.UUID | None = None,
    visibility: str = "private",
) -> Conversation:
    # Verify assistant exists and belongs to team
    result = await db.execute(select(Assistant).where(Assistant.id == assistant_id))
    assistant = result.scalar_one_or_none()
    if assistant is None or assistant.team_id != team_id:
        raise NotFoundError("Assistant not found in team")

    # Personal assistant conversations are always private
    if assistant.type == AssistantType.PERSONAL:
        if assistant.user_id != created_by:
            raise PermissionDeniedError("Not found")
        visibility = "private"

    conv = Conversation(
        assistant_id=assistant_id,
        team_id=team_id,
        workstream_id=workstream_id,
        visibility=ConversationVisibility(visibility),
        created_by=created_by,
    )
    db.add(conv)
    await db.commit()
    await db.refresh(conv)
    return conv


async def get_conversation(db: AsyncSession, conversation_id: uuid.UUID) -> Conversation:
    result = await db.execute(
        select(Conversation).where(
            and_(
                Conversation.id == conversation_id,
                Conversation.status != ConversationStatus.PURGED,
            )
        )
    )
    conv = result.scalar_one_or_none()
    if conv is None:
        raise NotFoundError("Conversation not found")
    return conv


async def list_conversations(
    db: AsyncSession,
    assistant_id: uuid.UUID,
    user_id: uuid.UUID,
    cursor: str | None,
    limit: int,
) -> CursorPage:
    query = select(Conversation).where(
        and_(
            Conversation.assistant_id == assistant_id,
            Conversation.status == ConversationStatus.ACTIVE,
            # Private only visible to creator
            (
                (Conversation.visibility == ConversationVisibility.SHARED)
                | (Conversation.created_by == user_id)
            ),
        )
    ).order_by(Conversation.created_at.desc()).limit(limit + 1)

    if cursor:
        cursor_id, cursor_ts = decode_cursor(cursor)
        query = query.where(Conversation.created_at < cursor_ts)

    result = await db.execute(query)
    items = list(result.scalars().all())

    next_cursor = None
    if len(items) > limit:
        items = items[:limit]
        last = items[-1]
        next_cursor = encode_cursor(last.id, last.created_at)

    return CursorPage(items=items, next_cursor=next_cursor)


async def delete_conversation(
    db: AsyncSession,
    conversation_id: uuid.UUID,
    user_id: uuid.UUID,
    expected_version: int,
) -> Conversation:
    conv = await get_conversation(db, conversation_id)

    if conv.created_by != user_id:
        raise PermissionDeniedError("Not found")

    if conv.status == ConversationStatus.TOMBSTONED:
        raise ValidationError("Conversation already deleted", details={"status": "tombstoned"})

    if conv.version != expected_version:
        raise ValidationError(
            "Version mismatch",
            details={"expected": expected_version, "actual": conv.version},
        )

    conv.status = ConversationStatus.TOMBSTONED
    conv.tombstoned_at = datetime.now(timezone.utc)
    conv.version += 1
    await db.commit()
    await db.refresh(conv)
    return conv


async def purge_tombstoned(db: AsyncSession, conversation_id: uuid.UUID) -> None:
    """Durable content purge — scrub message bodies for tombstoned conversation."""
    conv = await get_conversation(db, conversation_id)
    if conv.status != ConversationStatus.TOMBSTONED:
        return

    # Scrub message bodies
    result = await db.execute(
        select(Message).where(Message.conversation_id == conversation_id)
    )
    for msg in result.scalars().all():
        msg.body = {"purged": True}

    # Mark share previews consumed
    preview_result = await db.execute(
        select(SharePreview).where(SharePreview.conversation_id == conversation_id)
    )
    for preview in preview_result.scalars().all():
        preview.content_snapshot = {"purged": True}
        preview.consumed = True

    conv.status = ConversationStatus.PURGED
    await db.commit()


# --- Messages ---


async def append_message(
    db: AsyncSession,
    conversation_id: uuid.UUID,
    author_id: uuid.UUID,
    role: str,
    body: dict,
) -> Message:
    conv = await get_conversation(db, conversation_id)
    if conv.status != ConversationStatus.ACTIVE:
        raise ValidationError("Conversation is not active", details={"status": conv.status.value})

    msg = Message(
        conversation_id=conversation_id,
        author_id=author_id,
        role=MessageRole(role),
        body=body,
    )
    db.add(msg)

    # Bump conversation version
    conv.version += 1
    await db.commit()
    await db.refresh(msg)
    return msg


async def list_messages(
    db: AsyncSession,
    conversation_id: uuid.UUID,
    cursor: str | None,
    limit: int,
) -> CursorPage:
    query = (
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.asc())
        .limit(limit + 1)
    )

    if cursor:
        cursor_id, cursor_ts = decode_cursor(cursor)
        query = query.where(Message.created_at > cursor_ts)

    result = await db.execute(query)
    items = list(result.scalars().all())

    next_cursor = None
    if len(items) > limit:
        items = items[:limit]
        last = items[-1]
        next_cursor = encode_cursor(last.id, last.created_at)

    return CursorPage(items=items, next_cursor=next_cursor)


# --- Share Previews ---


async def create_share_preview(
    db: AsyncSession,
    conversation_id: uuid.UUID,
    user_id: uuid.UUID,
    selected_message_ids: list[uuid.UUID],
) -> SharePreview:
    conv = await get_conversation(db, conversation_id)
    if conv.created_by != user_id:
        raise PermissionDeniedError("Not found")
    if conv.status != ConversationStatus.ACTIVE:
        raise ValidationError("Conversation is not active", details={"status": conv.status.value})

    # Verify all selected messages belong to this conversation
    result = await db.execute(
        select(Message.id).where(
            and_(
                Message.conversation_id == conversation_id,
                Message.id.in_(selected_message_ids),
            )
        )
    )
    found_ids = {row[0] for row in result.all()}
    missing = set(selected_message_ids) - found_ids
    if missing:
        raise ValidationError(
            "Messages not found in conversation",
            details={"missing_ids": [str(m) for m in missing]},
        )

    # Build content snapshot
    msg_result = await db.execute(
        select(Message)
        .where(Message.id.in_(selected_message_ids))
        .order_by(Message.created_at.asc())
    )
    messages = msg_result.scalars().all()
    snapshot = {
        "messages": [
            {"id": str(m.id), "role": m.role.value, "body": m.body, "created_at": m.created_at.isoformat()}
            for m in messages
        ],
    }

    settings = get_settings()
    preview = SharePreview(
        conversation_id=conversation_id,
        created_by=user_id,
        selected_message_ids=selected_message_ids,
        content_snapshot=snapshot,
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=settings.share_preview_ttl_seconds),
    )
    db.add(preview)
    await db.commit()
    await db.refresh(preview)
    return preview


async def get_share_preview(db: AsyncSession, preview_id: uuid.UUID) -> SharePreview:
    result = await db.execute(select(SharePreview).where(SharePreview.id == preview_id))
    preview = result.scalar_one_or_none()
    if preview is None:
        raise NotFoundError("Share preview not found")
    if preview.expires_at < datetime.now(timezone.utc):
        raise ExpiredInputError("Share preview has expired")
    if preview.consumed:
        raise ValidationError("Share preview already consumed", details={})
    return preview


async def consume_preview(db: AsyncSession, preview_id: uuid.UUID) -> SharePreview:
    """Mark a preview as consumed (used to create a task)."""
    preview = await get_share_preview(db, preview_id)
    preview.consumed = True
    await db.commit()
    await db.refresh(preview)
    return preview
