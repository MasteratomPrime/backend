from typing import Any

from pydantic import BaseModel, Field


class WebhookEvent(BaseModel):
    idempotency_key: str = Field(...)
    event_type: str = Field(...)
    payload: dict[str, Any] = Field(...)

