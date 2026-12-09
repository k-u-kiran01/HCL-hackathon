"""Canonical SSE event envelope schema (Section 6.D)."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class SSEEventEnvelope(BaseModel):
    event_id: str
    event_type: str
    incident_id: UUID
    sequence_no: int
    timestamp: datetime
    actor: str = "system"
    payload: dict[str, Any] = Field(default_factory=dict)
