from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

CommAudience = Literal["executive", "engineering", "customer_status"]
CommChannel = Literal["war_room", "status_page", "slack_sim", "email_sim"]
AuditActorType = Literal["user", "agent", "system"]


class GenerateCommRequest(BaseModel):
    audience: CommAudience
    channel: CommChannel = "war_room"


class CommunicationAgentOutput(BaseModel):
    agent_name: Literal["communication_agent"] = "communication_agent"
    summary: str = Field(..., min_length=10, max_length=2000)
    evidence_refs: list[dict[str, Any]] = Field(default_factory=list)
    confidence: float = Field(..., ge=0.0, le=1.0)
    relevant_services: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    recommended_follow_up_checks: list[str] = Field(default_factory=list)
    insufficient_evidence: bool = False
    structured_details: dict[str, Any] = Field(default_factory=dict)
    title: str = Field(..., min_length=3, max_length=300)
    body_markdown: str = Field(..., min_length=10)
    channel: CommChannel = "war_room"


class StakeholderUpdateOut(BaseModel):
    id: UUID
    incident_id: UUID
    audience: CommAudience
    channel: CommChannel
    title: str
    body_markdown: str
    incident_status_at_time: str
    generated_by: str
    created_at: datetime

    model_config = {"from_attributes": True}


class KnowledgeArticleOut(BaseModel):
    id: UUID
    incident_id: UUID | None = None
    title: str
    summary: str
    root_cause_summary: str
    resolution_summary: str
    prevention_actions_json: list[str]
    affected_services_json: list[str]
    tags_json: list[str]
    raw_artifact_id: UUID | None = None
    is_indexed: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class KnowledgeSearchResultItem(BaseModel):
    article_id: UUID
    title: str
    summary: str
    root_cause_summary: str
    resolution_summary: str
    affected_services: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    raw_artifact_id: UUID | None = None
    similarity_score: float
    rerank_score: float
    matched_section: str | None = None


class KnowledgeSearchResponse(BaseModel):
    query: str
    items: list[KnowledgeSearchResultItem]
    total: int


class PostmortemResponse(BaseModel):
    article: KnowledgeArticleOut
    artifact_id: UUID
    incident_status: str
    warning: str | None = None


class AuditLogEntryOut(BaseModel):
    id: UUID
    incident_id: UUID | None = None
    actor_type: AuditActorType
    actor_id: str
    action: str
    resource_type: str
    resource_id: str
    details_json: dict[str, Any]
    prev_hash: str
    entry_hash: str
    created_at: datetime

    model_config = {"from_attributes": True}


class AuditLogListResponse(BaseModel):
    items: list[AuditLogEntryOut]
    total: int
    limit: int
    offset: int
    chain_valid: bool
