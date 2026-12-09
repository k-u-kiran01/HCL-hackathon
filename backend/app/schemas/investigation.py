from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


InvestigationStatusLiteral = Literal["queued", "running", "completed", "failed", "cancelled"]
InvestigationTriggerLiteral = Literal["initial", "rejection_feedback", "failed_recovery", "manual"]
SpecialistTargetLiteral = Literal[
    "monitoring_agent",
    "log_analysis_agent",
    "security_agent",
    "knowledge_retrieval_agent",
]


class TriggerInvestigationRequest(BaseModel):
    """Request body for POST /api/v1/incidents/{incident_id}/investigations."""

    trigger_reason: InvestigationTriggerLiteral = "manual"
    feedback_text: str | None = Field(default=None, max_length=4000)
    target_agents: list[SpecialistTargetLiteral] | None = None


class TriggerInvestigationResponse(BaseModel):
    """202 Accepted response for investigation trigger."""

    investigation_run_id: UUID
    incident_id: UUID
    run_number: int
    status: InvestigationStatusLiteral
    langgraph_thread_id: str


class AgentFindingRead(BaseModel):
    """Serialized AgentFinding matching PostgreSQL & Frontend contracts."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    investigation_run_id: UUID
    agent_name: str
    status: str
    summary: str
    confidence: float
    findings_json: dict[str, Any] = Field(default_factory=dict)
    relevant_services_json: list[str] = Field(default_factory=list)
    limitations_json: list[str] = Field(default_factory=list)
    follow_up_checks_json: list[str] = Field(default_factory=list)
    latency_ms: int | None = None
    token_usage_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class InvestigationRunRead(BaseModel):
    """Serialized InvestigationRun matching PostgreSQL & Frontend contracts."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    incident_id: UUID
    run_number: int
    status: str
    trigger_reason: str
    feedback_text: str | None = None
    target_agents_json: list[str] = Field(default_factory=list)
    langgraph_thread_id: str
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_message: str | None = None
    created_at: datetime
    agent_findings: list[AgentFindingRead] | None = None


class EvidenceRead(BaseModel):
    """Serialized Evidence item matching PostgreSQL & Frontend contracts."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    incident_id: UUID
    investigation_run_id: UUID
    discovered_by_agent: str
    source_type: str
    source_ref_id: str
    raw_artifact_id: UUID | None = None
    title: str
    excerpt: str
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    relevance_score: float
    is_contradictory: bool
    created_at: datetime


class RootCauseHypothesisRead(BaseModel):
    """Serialized RootCauseHypothesis matching PostgreSQL & Frontend contracts."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    incident_id: UUID
    investigation_run_id: UUID
    rank: int
    title: str
    description: str
    confidence: float
    confidence_basis: str
    supporting_evidence_ids_json: list[str] = Field(default_factory=list)
    contradicting_evidence_ids_json: list[str] = Field(default_factory=list)
    affected_service_ids_json: list[str] = Field(default_factory=list)
    status: str
    created_at: datetime
