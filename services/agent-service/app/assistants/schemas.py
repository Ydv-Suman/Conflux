"""Assistant request/response schemas."""
import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class AssistantResponse(BaseModel):
    id: uuid.UUID
    type: str
    team_id: uuid.UUID
    user_id: uuid.UUID | None
    display_name: str
    configuration: dict
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class UpdateConfigurationRequest(BaseModel):
    configuration: dict = Field(..., description="Full configuration replacement")
