"""Assistant identity and configuration models."""
import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Column, DateTime, Enum, ForeignKey, Index, String, Text,
    UniqueConstraint, func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID

from app.database import Base


class AssistantType(str, enum.Enum):
    PERSONAL = "personal"
    SHARED = "shared"


class Assistant(Base):
    __tablename__ = "assistants"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    type = Column(Enum(AssistantType, values_callable=lambda cls: [member.value for member in cls], name="assistant_type"), nullable=False)
    team_id = Column(UUID(as_uuid=True), nullable=False)
    # NULL for shared assistants; set for personal
    user_id = Column(UUID(as_uuid=True), nullable=True)
    display_name = Column(String(200), nullable=False)
    configuration = Column(JSONB, nullable=False, server_default="{}")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        # One shared assistant per team
        UniqueConstraint("team_id", "type", name="uq_shared_per_team",
                         info={"condition": "type = 'shared'"}),
        # One personal assistant per user per team
        UniqueConstraint("team_id", "user_id", "type", name="uq_personal_per_user_team"),
        Index("ix_assistants_team", "team_id"),
    )
