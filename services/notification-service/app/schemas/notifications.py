from datetime import datetime
from typing import Any, Literal
from uuid import UUID
from pydantic import BaseModel

Channel = Literal["bar", "floor", "admin"]


class Event(BaseModel):
    event_id: UUID
    event_type: str
    occurred_at: datetime
    correlation_id: str
    producer: str
    version: Literal[1]
    payload: dict[str, Any]


class Notification(BaseModel):
    event_id: UUID
    event_type: str
    occurred_at: datetime
    correlation_id: str
    message: str
    payload: dict[str, Any]
