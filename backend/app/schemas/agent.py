from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


AgentNameLiteral = Literal[
    "monitoring_agent",
    "log_analysis_agent",
    "security_agent",
    "knowledge_retrieval_agent",
    "root_cause_agent",
    "remediation_agent",
    "communication_agent",
]

SpecialistAgentNameLiteral = Literal[
    "monitoring_agent",
    "log_analysis_agent",
    "security_agent",
    "knowledge_retrieval_agent",
]

EvidenceSourceTypeLiteral = Literal[
    "metric",
    "log",
    "alert",
    "deployment",
    "security",
    "knowledge_article",
    "topology",
]


class EvidenceReference(BaseModel):
    """Reference to an incident signal or knowledge article discovered by an agent."""

    source_type: EvidenceSourceTypeLiteral
    source_ref_id: str  # MUST match a real normalized_event.id, knowledge_article.id, or service_id
    raw_artifact_id: UUID | None = None
    title: str = Field(..., max_length=300)
    excerpt: str = Field(..., max_length=2000)
    relevance_score: float = Field(..., ge=0.0, le=1.0)
    is_contradictory: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)


class AgentFindingOutput(BaseModel):
    """Canonical structured output contract shared across all 7 system agents."""

    agent_name: AgentNameLiteral
    summary: str = Field(..., min_length=10, max_length=2000)
    evidence_refs: list[EvidenceReference] = Field(default_factory=list)
    confidence: float = Field(..., ge=0.0, le=1.0)
    relevant_services: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    recommended_follow_up_checks: list[str] = Field(default_factory=list)
    insufficient_evidence: bool = False
    structured_details: dict[str, Any] = Field(default_factory=dict)


class SpecialistAgentInput(BaseModel):
    """Canonical input payload passed into each of the 4 parallel specialist agents."""

    incident_id: UUID
    investigation_run_id: UUID
    incident_title: str
    incident_severity: str
    primary_service: str
    events: list[dict[str, Any]]
    service_topology: dict[str, Any]
    feedback_text: str | None = None
    prior_hypotheses: list[dict[str, Any]] = Field(default_factory=list)


class AnomalousMetricItem(BaseModel):
    service: str
    metric: str
    baseline: float
    observed: float
    delta_pct: float


class DeploymentCorrelationItem(BaseModel):
    deployment_id: str
    service: str
    seconds_before_spike: int


class MonitoringStructuredDetails(BaseModel):
    anomalous_metrics: list[AnomalousMetricItem] = Field(default_factory=list)
    deployment_correlations: list[DeploymentCorrelationItem] = Field(default_factory=list)


class MonitoringAgentOutput(AgentFindingOutput):
    agent_name: Literal["monitoring_agent"] = "monitoring_agent"
    structured_details: MonitoringStructuredDetails = Field(default_factory=MonitoringStructuredDetails)


class ErrorClusterItem(BaseModel):
    signature: str
    count: int
    first_seen: str
    sample_trace_id: str | None = None


class DismissedRedHerringItem(BaseModel):
    event_id: str
    reason: str


class LogAnalysisStructuredDetails(BaseModel):
    error_clusters: list[ErrorClusterItem] = Field(default_factory=list)
    red_herrings_dismissed: list[DismissedRedHerringItem] = Field(default_factory=list)


class LogAnalysisAgentOutput(AgentFindingOutput):
    agent_name: Literal["log_analysis_agent"] = "log_analysis_agent"
    structured_details: LogAnalysisStructuredDetails = Field(default_factory=LogAnalysisStructuredDetails)


class SecurityStructuredDetails(BaseModel):
    threat_detected: bool = False
    attack_vector: str | None = None
    suspicious_cidrs: list[str] = Field(default_factory=list)
    auth_failure_ratio: float | None = None
    affected_endpoints: list[str] = Field(default_factory=list)


class SecurityAgentOutput(AgentFindingOutput):
    agent_name: Literal["security_agent"] = "security_agent"
    structured_details: SecurityStructuredDetails = Field(default_factory=SecurityStructuredDetails)


class MatchedArticleItem(BaseModel):
    article_id: str
    title: str
    similarity_score: float
    rerank_score: float
    prior_resolution: str


class KnowledgeRetrievalStructuredDetails(BaseModel):
    matched_articles: list[MatchedArticleItem] = Field(default_factory=list)


class KnowledgeRetrievalAgentOutput(AgentFindingOutput):
    agent_name: Literal["knowledge_retrieval_agent"] = "knowledge_retrieval_agent"
    structured_details: KnowledgeRetrievalStructuredDetails = Field(
        default_factory=KnowledgeRetrievalStructuredDetails
    )


class RankedHypothesisItem(BaseModel):
    rank: int = Field(..., ge=1, le=5)
    title: str = Field(..., max_length=300)
    description: str
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    contradicting_evidence_ids: list[str] = Field(default_factory=list)
    affected_services: list[str] = Field(default_factory=list)
    causal_chain: list[str] = Field(default_factory=list)
    llm_raw_confidence: float = Field(..., ge=0.0, le=1.0)


class RCAGenerationOutput(AgentFindingOutput):
    agent_name: Literal["root_cause_agent"] = "root_cause_agent"
    hypotheses: list[RankedHypothesisItem] = Field(default_factory=list)
    contradictions_summary: list[str] = Field(default_factory=list)
    insufficient_evidence_reason: str | None = None
