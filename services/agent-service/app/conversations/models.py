"""Conversation, message, and share preview models."""
import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Column, DateTime, Enum, ForeignKey, Index, Integer, String, Text,
    UniqueConstraint, func, Boolean,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID

from app.database import Base


class ConversationVisibility(str, enum.Enum):
    PRIVATE = "private"
    SHARED = "shared"


class ConversationStatus(str, enum.Enum):
    ACTIVE = "active"
    TOMBSTONED = "tombstoned"
    PURGED = "purged"


class MessageRole(str, enum.Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    assistant_id = Column(UUID(as_uuid=True), ForeignKey("assistants.id"), nullable=False)
    team_id = Column(UUID(as_uuid=True), nullable=False)
    workstream_id = Column(UUID(as_uuid=True), nullable=True)
    visibility = Column(
        Enum(ConversationVisibility, values_callable=lambda cls: [member.value for member in cls], name="conversation_visibility"),
        nullable=False, default=ConversationVisibility.PRIVATE,
    )
    status = Column(
        Enum(ConversationStatus, values_callable=lambda cls: [member.value for member in cls], name="conversation_status"),
        nullable=False, default=ConversationStatus.ACTIVE,
    )
    version = Column(Integer, nullable=False, default=1)
    created_by = Column(UUID(as_uuid=True), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    tombstoned_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_conversations_assistant", "assistant_id"),
        Index("ix_conversations_team", "team_id"),
    )


class Message(Base):
    __tablename__ = "messages"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id = Column(UUID(as_uuid=True), ForeignKey("conversations.id"), nullable=False)
    author_id = Column(UUID(as_uuid=True), nullable=False)
    role = Column(Enum(MessageRole, values_callable=lambda cls: [member.value for member in cls], name="message_role"), nullable=False)
    body = Column(JSONB, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_messages_conversation", "conversation_id", "created_at"),
    )


class SharePreview(Base):
    __tablename__ = "share_previews"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id = Column(UUID(as_uuid=True), ForeignKey("conversations.id"), nullable=False)
    created_by = Column(UUID(as_uuid=True), nullable=False)
    selected_message_ids = Column(ARRAY(UUID(as_uuid=True)), nullable=False)
    content_snapshot = Column(JSONB, nullable=False)
    consumed = Column(Boolean, nullable=False, default=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
