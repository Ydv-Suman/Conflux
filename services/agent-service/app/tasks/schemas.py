import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.tasks.models import CommentStatus, TaskStatus


# --- Requests ---


class CreateTaskRequest(BaseModel):
    team_id: uuid.UUID
    project_id: uuid.UUID
    workstream_id: uuid.UUID
    title: str = Field(min_length=1, max_length=500)
    body: dict = Field(default_factory=dict)
    acceptance_criteria: str = ""
    share_preview_id: uuid.UUID | None = None


class CreateSpecificationRequest(BaseModel):
    body: dict = Field(default_factory=dict)
    acceptance_criteria: str = ""


class CreateCommentRequest(BaseModel):
    body: str = Field(min_length=1, max_length=10000)


class ControlAction(BaseModel):
    action: str = Field(pattern="^(acquire|renew|release|transfer|takeover)$")
    expected_version: int | None = None
    transfer_to: uuid.UUID | None = None
    reason: str | None = None


class UpdateTaskStatusRequest(BaseModel):
    status: TaskStatus


# --- Responses ---


class TaskResponse(BaseModel):
    id: uuid.UUID
    team_id: uuid.UUID
    project_id: uuid.UUID
    workstream_id: uuid.UUID
    owner_id: uuid.UUID
    title: str
    status: TaskStatus
    current_specification_version: int | None = None
    control_holder_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class SpecificationResponse(BaseModel):
    id: uuid.UUID
    task_id: uuid.UUID
    version: int
    body: dict
    acceptance_criteria: str
    created_by: uuid.UUID
    created_at: datetime

    model_config = {"from_attributes": True}


class CommentResponse(BaseModel):
    id: uuid.UUID
    task_id: uuid.UUID
    author_id: uuid.UUID
    body: str
    status: CommentStatus
    created_at: datetime

    model_config = {"from_attributes": True}


class ControlLeaseResponse(BaseModel):
    task_id: uuid.UUID
    holder_id: uuid.UUID
    version: int
    expires_at: datetime
    acquired_at: datetime

    model_config = {"from_attributes": True}
