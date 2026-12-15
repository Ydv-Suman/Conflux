import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.runs.models import RunStatus


class CreateRunRequest(BaseModel):
    specification_version: int
    files: list[dict] = Field(
        min_length=1,
        max_length=20,
        description="Array of {path, content, hash} from client-selected files",
    )


class RunResponse(BaseModel):
    id: uuid.UUID
    task_id: uuid.UUID
    specification_version: int
    status: RunStatus
    initiator_id: uuid.UUID
    deadline: datetime
    cancellation_intent: bool
    result_candidate_id: uuid.UUID | None = None
    created_at: datetime
    completed_at: datetime | None = None

    model_config = {"from_attributes": True}


class RunEventResponse(BaseModel):
    id: uuid.UUID
    run_id: uuid.UUID
    sequence: int
    event_type: str
    payload: dict
    created_at: datetime

    model_config = {"from_attributes": True}
