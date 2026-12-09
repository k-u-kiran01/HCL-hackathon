"""Event ingestion, normalized event, raw artifact, and scenario schemas."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.db.models import ArtifactType, EventSourceType, SeverityLevel


class IngestEventRequest(BaseModel):
    source_type: EventSourceType
    source_system: str = Field(min_length=1, max_length=100)
    event_type: str = Field(min_length=1, max_length=120)
    service_name: str = Field(min_length=1, max_length=120)
    severity: SeverityLevel = SeverityLevel.SEV3
    occurred_at: datetime
    trace_id: str | None = Field(default=None, max_length=128)
    deployment_id: str | None = Field(default=None, max_length=128)
    error_signature: str | None = Field(default=None, max_length=255)
    message: str = Field(min_length=1)
    payload: dict[str, Any] = Field(default_factory=dict)


class BatchIngestEventRequest(BaseModel):
    events: list[IngestEventRequest] = Field(min_length=1, max_length=200)


class IngestEventResponse(BaseModel):
    event_id: UUID
    deduplicated: bool
    incident_id: UUID | None = None
    incident_key: str | None = None
    incident_created: bool = False
    correlation_reason: str | None = None
    correlation_score: float | None = None
    raw_artifact_id: UUID | None = None


class BatchIngestEventResponse(BaseModel):
    total_received: int
    ingested: int
    deduplicated: int
    results: list[IngestEventResponse]


class NormalizedEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    source_type: EventSourceType
    source_system: str
    event_type: str
    service_id: UUID | None
    service_name: str
    severity: SeverityLevel
    occurred_at: datetime
    trace_id: str | None
    deployment_id: str | None
    error_signature: str | None
    message: str
    dedup_hash: str
    payload_json: dict[str, Any]
    raw_artifact_id: UUID | None
    created_at: datetime
    correlation_reason: str | None = None
    correlation_score: float | None = None
    linked_at: datetime | None = None


class RawArtifactRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    artifact_type: ArtifactType
    content_type: str
    storage_path: str
    sha256_checksum: str
    byte_size: int
    metadata_json: dict[str, Any]
    created_at: datetime


class ScenarioSummary(BaseModel):
    scenario_id: str
    name: str
    description: str
    primary_service: str
    expected_severity: str
    ground_truth_rca: str
    expected_remediation: str
    expected_recovery: str
    event_count: int


class ScenarioTriggerRequest(BaseModel):
    auto_investigate: bool = True
    reset_sandbox: bool = False


class ScenarioTriggerResponse(BaseModel):
    scenario_id: str
    events_ingested: int
    events_deduplicated: int
    incident_id: UUID | None = None
    incident_key: str | None = None
    investigation_run_id: UUID | None = None
    results: list[IngestEventResponse]
