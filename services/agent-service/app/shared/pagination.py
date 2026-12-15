import base64
import uuid
from datetime import datetime

from pydantic import BaseModel


class CursorPage(BaseModel):
    items: list
    next_cursor: str | None = None


def encode_cursor(item_id: uuid.UUID, created_at: datetime) -> str:
    raw = f"{item_id}|{created_at.isoformat()}"
    return base64.urlsafe_b64encode(raw.encode()).decode()


def decode_cursor(cursor: str) -> tuple[uuid.UUID, datetime]:
    raw = base64.urlsafe_b64decode(cursor.encode()).decode()
    id_str, dt_str = raw.split("|", 1)
    return uuid.UUID(id_str), datetime.fromisoformat(dt_str)
