"""Incident Pydantic schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.db.models import IncidentStatus, SeverityLevel


class IncidentSummaryCounts(BaseModel):
    events_count: int = 0
    investigations_count: int = 0
    evidence_count: int = 0
    hypotheses_count: int = 0
    remediations_count: int = 0
    communications_count: int = 0


class IncidentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    incident_key: str
    title: str
    summary: str
    status: IncidentStatus
    severity: SeverityLevel
    primary_service_id: UUID | None
    primary_service_name: str | None = None
    correlation_key: str
    scenario_id: str | None
    version: int
    detected_at: datetime
    resolved_at: datetime | None
    mttr_seconds: int | None
    created_at: datetime
    updated_at: datetime


class IncidentDetailRead(IncidentRead):
    summary_counts: IncidentSummaryCounts


class IncidentUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    summary: str | None = None
    severity: SeverityLevel | None = None
    status: IncidentStatus | None = None
    expected_version: int | None = Field(default=None, ge=1)
