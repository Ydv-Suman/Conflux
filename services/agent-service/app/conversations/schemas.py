"""Conversation request/response schemas."""
import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class CreateConversationRequest(BaseModel):
    assistant_id: uuid.UUID
    team_id: uuid.UUID
    workstream_id: uuid.UUID | None = None
    visibility: str = "private"


class ConversationResponse(BaseModel):
    id: uuid.UUID
    assistant_id: uuid.UUID
    team_id: uuid.UUID
    workstream_id: uuid.UUID | None
    visibility: str
    status: str
    version: int
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CreateMessageRequest(BaseModel):
    role: str = "user"
    body: dict = Field(..., description="Message content as structured JSON")


class MessageResponse(BaseModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    author_id: uuid.UUID
    role: str
    body: dict
    created_at: datetime

    model_config = {"from_attributes": True}


class SharePreviewRequest(BaseModel):
    selected_message_ids: list[uuid.UUID] = Field(..., min_length=1, max_length=50)


class SharePreviewResponse(BaseModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    created_by: uuid.UUID
    selected_message_ids: list[uuid.UUID]
    content_snapshot: dict
    consumed: bool
    expires_at: datetime
    created_at: datetime

    model_config = {"from_attributes": True}
