"""Canonical SQLAlchemy 2.x ORM models and enums for all 19 War Room tables."""

from datetime import datetime, timezone
import enum
from typing import Any
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _jsonb_type() -> sa.types.TypeEngine[Any]:
    return sa.JSON().with_variant(JSONB(astext_type=sa.Text()), "postgresql")


def _char64_type() -> sa.types.TypeEngine[str]:
    return sa.String(64).with_variant(sa.CHAR(64), "postgresql")


def _pg_enum(enum_cls: type[enum.Enum], pg_name: str) -> SAEnum:
    return SAEnum(
        enum_cls,
        name=pg_name,
        values_callable=lambda obj: [item.value for item in obj],
        create_constraint=True,
    )


# ==================== ENUMS ====================


class UserRole(str, enum.Enum):
    VIEWER = "viewer"
    RESPONDER = "responder"
    APPROVER = "approver"
    ADMIN = "admin"


class ServiceTier(str, enum.Enum):
    TIER0 = "tier0"
    TIER1 = "tier1"
    TIER2 = "tier2"
    TIER3 = "tier3"


class DependencyType(str, enum.Enum):
    SYNC_HTTP = "sync_http"
    ASYNC_QUEUE = "async_queue"
    DATABASE = "database"
    CACHE = "cache"
    AUTH = "auth"
    EXTERNAL = "external"


class SeverityLevel(str, enum.Enum):
    SEV1 = "sev1"
    SEV2 = "sev2"
    SEV3 = "sev3"
    SEV4 = "sev4"


class IncidentStatus(str, enum.Enum):
    DETECTED = "detected"
    CORRELATING = "correlating"
    INVESTIGATING = "investigating"
    RCA_READY = "rca_ready"
    REMEDIATION_PROPOSED = "remediation_proposed"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    EXECUTING = "executing"
    VERIFYING_RECOVERY = "verifying_recovery"
    RESOLVED = "resolved"
    CLOSED = "closed"


class EventSourceType(str, enum.Enum):
    ALERT = "alert"
    METRIC = "metric"
    LOG = "log"
    DEPLOYMENT = "deployment"
    SECURITY = "security"
    TRACE = "trace"


class ArtifactType(str, enum.Enum):
    RAW_LOG = "raw_log"
    METRIC_SNAPSHOT = "metric_snapshot"
    ALERT_PAYLOAD = "alert_payload"
    EXECUTION_OUTPUT = "execution_output"
    POSTMORTEM_MD = "postmortem_md"
    SECURITY_TRACE = "security_trace"


class InvestigationStatus(str, enum.Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class InvestigationTrigger(str, enum.Enum):
    INITIAL = "initial"
    REJECTION_FEEDBACK = "rejection_feedback"
    FAILED_RECOVERY = "failed_recovery"
    MANUAL = "manual"


class AgentNameType(str, enum.Enum):
    MONITORING_AGENT = "monitoring_agent"
    LOG_ANALYSIS_AGENT = "log_analysis_agent"
    SECURITY_AGENT = "security_agent"
    KNOWLEDGE_RETRIEVAL_AGENT = "knowledge_retrieval_agent"
    ROOT_CAUSE_AGENT = "root_cause_agent"
    REMEDIATION_AGENT = "remediation_agent"
    COMMUNICATION_AGENT = "communication_agent"


class AgentRunStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class EvidenceSourceType(str, enum.Enum):
    METRIC = "metric"
    LOG = "log"
    ALERT = "alert"
    DEPLOYMENT = "deployment"
    SECURITY = "security"
    KNOWLEDGE_ARTICLE = "knowledge_article"
    TOPOLOGY = "topology"


class HypothesisStatus(str, enum.Enum):
    PROPOSED = "proposed"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"


class RemediationActionType(str, enum.Enum):
    ROLLBACK_DEPLOYMENT = "rollback_deployment"
    RESTART_SERVICE = "restart_service"
    SCALE_REPLICAS = "scale_replicas"
    ADJUST_DB_POOL = "adjust_db_pool"
    FLUSH_CACHE = "flush_cache"
    ENABLE_RATE_LIMIT = "enable_rate_limit"
    BLOCK_IP_RANGE = "block_ip_range"
    TOGGLE_FEATURE_FLAG = "toggle_feature_flag"


class RiskLevel(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class PolicyStatus(str, enum.Enum):
    PENDING = "pending"
    PASSED = "passed"
    FAILED = "failed"


class RemediationStatus(str, enum.Enum):
    PROPOSED = "proposed"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    EXECUTING = "executing"
    EXECUTED = "executed"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"


class ApprovalDecision(str, enum.Enum):
    APPROVED = "approved"
    REJECTED = "rejected"


class ExecutionStatus(str, enum.Enum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"


class VerificationStatus(str, enum.Enum):
    PENDING = "pending"
    PASSED = "passed"
    FAILED = "failed"
    INCONCLUSIVE = "inconclusive"


class CommAudience(str, enum.Enum):
    EXECUTIVE = "executive"
    ENGINEERING = "engineering"
    CUSTOMER_STATUS = "customer_status"


class CommChannel(str, enum.Enum):
    WAR_ROOM = "war_room"
    STATUS_PAGE = "status_page"
    SLACK_SIM = "slack_sim"
    EMAIL_SIM = "email_sim"


class AuditActorType(str, enum.Enum):
    USER = "user"
    AGENT = "agent"
    SYSTEM = "system"


class EvaluationMode(str, enum.Enum):
    AGENT_ASSISTED = "agent_assisted"
    MANUAL_BASELINE = "manual_baseline"


# ==================== MODELS (19 TABLES) ====================


class User(Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        _pg_enum(UserRole, "user_role"), nullable=False, default=UserRole.VIEWER
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class Service(Base):
    __tablename__ = "services"
    __table_args__ = (CheckConstraint("replicas >= 0", name="ck_services_replicas_nonneg"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    tier: Mapped[ServiceTier] = mapped_column(
        _pg_enum(ServiceTier, "service_tier"), nullable=False, default=ServiceTier.TIER1
    )
    owner_team: Mapped[str] = mapped_column(String(120), nullable=False)
    repository_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    current_version: Mapped[str] = mapped_column(String(64), nullable=False, default="1.0.0")
    replicas: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        _jsonb_type(), nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class ServiceDependency(Base):
    __tablename__ = "service_dependencies"
    __table_args__ = (
        UniqueConstraint(
            "source_service_id",
            "target_service_id",
            "dependency_type",
            name="uq_service_dep",
        ),
        CheckConstraint("source_service_id <> target_service_id", name="ck_no_self_dep"),
        Index("idx_service_deps_source", "source_service_id"),
        Index("idx_service_deps_target", "target_service_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    source_service_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("services.id", ondelete="CASCADE"), nullable=False
    )
    target_service_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("services.id", ondelete="CASCADE"), nullable=False
    )
    dependency_type: Mapped[DependencyType] = mapped_column(
        _pg_enum(DependencyType, "dependency_type"),
        nullable=False,
        default=DependencyType.SYNC_HTTP,
    )
    is_critical: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )

    source_service: Mapped["Service"] = relationship(foreign_keys=[source_service_id])
    target_service: Mapped["Service"] = relationship(foreign_keys=[target_service_id])


class RawArtifact(Base):
    __tablename__ = "raw_artifacts"
    __table_args__ = (
        CheckConstraint("byte_size >= 0", name="ck_raw_artifacts_byte_size_nonneg"),
        Index("idx_raw_artifacts_sha256", "sha256_checksum"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    artifact_type: Mapped[ArtifactType] = mapped_column(
        _pg_enum(ArtifactType, "artifact_type"), nullable=False
    )
    content_type: Mapped[str] = mapped_column(
        String(120), nullable=False, default="application/json"
    )
    storage_path: Mapped[str] = mapped_column(String(500), nullable=False, unique=True)
    sha256_checksum: Mapped[str] = mapped_column(_char64_type(), nullable=False)
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        _jsonb_type(), nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class Incident(Base):
    __tablename__ = "incidents"
    __table_args__ = (
        CheckConstraint(
            "mttr_seconds IS NULL OR mttr_seconds >= 0",
            name="ck_incidents_mttr_nonneg",
        ),
        Index("idx_incidents_status", "status"),
        Index("idx_incidents_severity", "severity"),
        Index("idx_incidents_correlation_key", "correlation_key"),
        Index("idx_incidents_detected_at", sa.desc("detected_at")),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    incident_key: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[IncidentStatus] = mapped_column(
        _pg_enum(IncidentStatus, "incident_status"),
        nullable=False,
        default=IncidentStatus.DETECTED,
    )
    severity: Mapped[SeverityLevel] = mapped_column(
        _pg_enum(SeverityLevel, "severity_level"),
        nullable=False,
        default=SeverityLevel.SEV2,
    )
    primary_service_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("services.id", ondelete="SET NULL"), nullable=True
    )
    correlation_key: Mapped[str] = mapped_column(String(255), nullable=False)
    scenario_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    mttr_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    primary_service: Mapped["Service | None"] = relationship(foreign_keys=[primary_service_id])


class NormalizedEvent(Base):
    __tablename__ = "normalized_events"
    __table_args__ = (
        Index("idx_norm_events_service_time", "service_id", sa.desc("occurred_at")),
        Index(
            "idx_norm_events_trace",
            "trace_id",
            postgresql_where=text("trace_id IS NOT NULL"),
        ),
        Index(
            "idx_norm_events_deploy",
            "deployment_id",
            postgresql_where=text("deployment_id IS NOT NULL"),
        ),
        Index(
            "idx_norm_events_err_sig",
            "error_signature",
            postgresql_where=text("error_signature IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    source_type: Mapped[EventSourceType] = mapped_column(
        _pg_enum(EventSourceType, "event_source_type"), nullable=False
    )
    source_system: Mapped[str] = mapped_column(String(100), nullable=False)
    event_type: Mapped[str] = mapped_column(String(120), nullable=False)
    service_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("services.id", ondelete="SET NULL"), nullable=True
    )
    service_name: Mapped[str] = mapped_column(String(120), nullable=False)
    severity: Mapped[SeverityLevel] = mapped_column(
        _pg_enum(SeverityLevel, "severity_level"),
        nullable=False,
        default=SeverityLevel.SEV3,
    )
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    trace_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    deployment_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    error_signature: Mapped[str | None] = mapped_column(String(255), nullable=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    dedup_hash: Mapped[str] = mapped_column(_char64_type(), nullable=False, unique=True)
    payload_json: Mapped[dict[str, Any]] = mapped_column(
        _jsonb_type(), nullable=False, default=dict
    )
    raw_artifact_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("raw_artifacts.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class IncidentEvent(Base):
    __tablename__ = "incident_events"
    __table_args__ = (
        UniqueConstraint("incident_id", "event_id", name="uq_incident_event"),
        CheckConstraint(
            "correlation_score >= 0 AND correlation_score <= 1",
            name="ck_incident_events_score_range",
        ),
        Index("idx_incident_events_incident", "incident_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    incident_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    event_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("normalized_events.id", ondelete="CASCADE"), nullable=False
    )
    correlation_reason: Mapped[str] = mapped_column(String(120), nullable=False)
    correlation_score: Mapped[float] = mapped_column(Numeric(4, 3), nullable=False)
    linked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )

    event: Mapped["NormalizedEvent"] = relationship()


class InvestigationRun(Base):
    __tablename__ = "investigation_runs"
    __table_args__ = (
        UniqueConstraint("incident_id", "run_number", name="uq_investigation_run_num"),
        CheckConstraint("run_number >= 1", name="ck_inv_run_num_pos"),
        Index("idx_inv_runs_incident", "incident_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    incident_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    run_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[InvestigationStatus] = mapped_column(
        _pg_enum(InvestigationStatus, "investigation_status"),
        nullable=False,
        default=InvestigationStatus.QUEUED,
    )
    trigger_reason: Mapped[InvestigationTrigger] = mapped_column(
        _pg_enum(InvestigationTrigger, "investigation_trigger"),
        nullable=False,
        default=InvestigationTrigger.INITIAL,
    )
    feedback_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_agents_json: Mapped[list[Any]] = mapped_column(
        _jsonb_type(), nullable=False, default=list
    )
    langgraph_thread_id: Mapped[str] = mapped_column(String(128), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class AgentFinding(Base):
    __tablename__ = "agent_findings"
    __table_args__ = (
        UniqueConstraint("investigation_run_id", "agent_name", name="uq_run_agent"),
        CheckConstraint(
            "confidence >= 0 AND confidence <= 1", name="ck_agent_findings_conf_range"
        ),
        CheckConstraint(
            "latency_ms IS NULL OR latency_ms >= 0", name="ck_agent_findings_latency_nonneg"
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    investigation_run_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("investigation_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    agent_name: Mapped[AgentNameType] = mapped_column(
        _pg_enum(AgentNameType, "agent_name_type"), nullable=False
    )
    status: Mapped[AgentRunStatus] = mapped_column(
        _pg_enum(AgentRunStatus, "agent_run_status"),
        nullable=False,
        default=AgentRunStatus.PENDING,
    )
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    confidence: Mapped[float] = mapped_column(Numeric(4, 3), nullable=False, default=0.0)
    findings_json: Mapped[dict[str, Any]] = mapped_column(
        _jsonb_type(), nullable=False, default=dict
    )
    relevant_services_json: Mapped[list[Any]] = mapped_column(
        _jsonb_type(), nullable=False, default=list
    )
    limitations_json: Mapped[list[Any]] = mapped_column(
        _jsonb_type(), nullable=False, default=list
    )
    follow_up_checks_json: Mapped[list[Any]] = mapped_column(
        _jsonb_type(), nullable=False, default=list
    )
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    token_usage_json: Mapped[dict[str, Any]] = mapped_column(
        _jsonb_type(), nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class Evidence(Base):
    __tablename__ = "evidence"
    __table_args__ = (
        CheckConstraint(
            "relevance_score >= 0 AND relevance_score <= 1",
            name="ck_evidence_relevance_range",
        ),
        Index("idx_evidence_incident", "incident_id"),
        Index("idx_evidence_run", "investigation_run_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    incident_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    investigation_run_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("investigation_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    discovered_by_agent: Mapped[AgentNameType] = mapped_column(
        _pg_enum(AgentNameType, "agent_name_type"), nullable=False
    )
    source_type: Mapped[EvidenceSourceType] = mapped_column(
        _pg_enum(EvidenceSourceType, "evidence_source_type"), nullable=False
    )
    source_ref_id: Mapped[str] = mapped_column(String(255), nullable=False)
    raw_artifact_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("raw_artifacts.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    excerpt: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        _jsonb_type(), nullable=False, default=dict
    )
    relevance_score: Mapped[float] = mapped_column(Numeric(4, 3), nullable=False, default=0.5)
    is_contradictory: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class RootCauseHypothesis(Base):
    __tablename__ = "root_cause_hypotheses"
    __table_args__ = (
        UniqueConstraint("investigation_run_id", "rank", name="uq_run_hypothesis_rank"),
        CheckConstraint("rank >= 1", name="ck_hypotheses_rank_pos"),
        CheckConstraint(
            "confidence >= 0 AND confidence <= 1", name="ck_hypotheses_conf_range"
        ),
        Index("idx_hypotheses_incident", "incident_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    incident_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    investigation_run_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("investigation_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Numeric(4, 3), nullable=False)
    confidence_basis: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_evidence_ids_json: Mapped[list[Any]] = mapped_column(
        _jsonb_type(), nullable=False, default=list
    )
    contradicting_evidence_ids_json: Mapped[list[Any]] = mapped_column(
        _jsonb_type(), nullable=False, default=list
    )
    affected_service_ids_json: Mapped[list[Any]] = mapped_column(
        _jsonb_type(), nullable=False, default=list
    )
    status: Mapped[HypothesisStatus] = mapped_column(
        _pg_enum(HypothesisStatus, "hypothesis_status"),
        nullable=False,
        default=HypothesisStatus.PROPOSED,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class RemediationAction(Base):
    __tablename__ = "remediation_actions"
    __table_args__ = (
        CheckConstraint("version >= 1", name="ck_remediation_version_pos"),
        Index("idx_remediations_incident", "incident_id"),
        Index("idx_remediations_status", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    incident_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    investigation_run_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("investigation_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    hypothesis_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("root_cause_hypotheses.id", ondelete="RESTRICT"),
        nullable=False,
    )
    action_type: Mapped[RemediationActionType] = mapped_column(
        _pg_enum(RemediationActionType, "remediation_action_type"), nullable=False
    )
    target_service_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("services.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    parameters_json: Mapped[dict[str, Any]] = mapped_column(
        _jsonb_type(), nullable=False, default=dict
    )
    parameters_sha256: Mapped[str] = mapped_column(_char64_type(), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    risk_level: Mapped[RiskLevel] = mapped_column(
        _pg_enum(RiskLevel, "risk_level"), nullable=False, default=RiskLevel.MEDIUM
    )
    rollback_plan_json: Mapped[dict[str, Any]] = mapped_column(
        _jsonb_type(), nullable=False, default=dict
    )
    expected_impact: Mapped[str] = mapped_column(Text, nullable=False)
    policy_validation_status: Mapped[PolicyStatus] = mapped_column(
        _pg_enum(PolicyStatus, "policy_status"),
        nullable=False,
        default=PolicyStatus.PENDING,
    )
    policy_violations_json: Mapped[list[Any]] = mapped_column(
        _jsonb_type(), nullable=False, default=list
    )
    status: Mapped[RemediationStatus] = mapped_column(
        _pg_enum(RemediationStatus, "remediation_status"),
        nullable=False,
        default=RemediationStatus.PROPOSED,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class HumanApproval(Base):
    __tablename__ = "human_approvals"
    __table_args__ = (Index("idx_approvals_remediation", "remediation_action_id"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    incident_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    remediation_action_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("remediation_actions.id", ondelete="CASCADE"),
        nullable=False,
    )
    action_version: Mapped[int] = mapped_column(Integer, nullable=False)
    action_parameters_sha256: Mapped[str] = mapped_column(_char64_type(), nullable=False)
    decision: Mapped[ApprovalDecision] = mapped_column(
        _pg_enum(ApprovalDecision, "approval_decision"), nullable=False
    )
    decided_by_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class ExecutionRun(Base):
    __tablename__ = "execution_runs"
    __table_args__ = (Index("idx_executions_incident", "incident_id"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    incident_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    remediation_action_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("remediation_actions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    approval_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("human_approvals.id", ondelete="RESTRICT"),
        nullable=False,
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    status: Mapped[ExecutionStatus] = mapped_column(
        _pg_enum(ExecutionStatus, "execution_status"),
        nullable=False,
        default=ExecutionStatus.QUEUED,
    )
    sandbox_target: Mapped[str] = mapped_column(String(200), nullable=False)
    command_summary: Mapped[str] = mapped_column(Text, nullable=False)
    stdout_artifact_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("raw_artifacts.id", ondelete="SET NULL"), nullable=True
    )
    result_json: Mapped[dict[str, Any]] = mapped_column(
        _jsonb_type(), nullable=False, default=dict
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class RecoveryVerification(Base):
    __tablename__ = "recovery_verifications"
    __table_args__ = (Index("idx_verifications_incident", "incident_id"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    incident_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    execution_run_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("execution_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[VerificationStatus] = mapped_column(
        _pg_enum(VerificationStatus, "verification_status"),
        nullable=False,
        default=VerificationStatus.PENDING,
    )
    checks_json: Mapped[list[Any]] = mapped_column(_jsonb_type(), nullable=False, default=list)
    metrics_snapshot_json: Mapped[dict[str, Any]] = mapped_column(
        _jsonb_type(), nullable=False, default=dict
    )
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    verified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class StakeholderUpdate(Base):
    __tablename__ = "stakeholder_updates"
    __table_args__ = (
        Index("idx_comms_incident", "incident_id", sa.desc("created_at")),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    incident_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    audience: Mapped[CommAudience] = mapped_column(
        _pg_enum(CommAudience, "comm_audience"), nullable=False
    )
    channel: Mapped[CommChannel] = mapped_column(
        _pg_enum(CommChannel, "comm_channel"),
        nullable=False,
        default=CommChannel.WAR_ROOM,
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    body_markdown: Mapped[str] = mapped_column(Text, nullable=False)
    incident_status_at_time: Mapped[IncidentStatus] = mapped_column(
        _pg_enum(IncidentStatus, "incident_status"), nullable=False
    )
    generated_by: Mapped[str] = mapped_column(
        String(100), nullable=False, default="communication_agent"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class KnowledgeArticle(Base):
    __tablename__ = "knowledge_articles"
    __table_args__ = (Index("idx_knowledge_incident", "incident_id"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    incident_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    root_cause_summary: Mapped[str] = mapped_column(Text, nullable=False)
    resolution_summary: Mapped[str] = mapped_column(Text, nullable=False)
    prevention_actions_json: Mapped[list[Any]] = mapped_column(
        _jsonb_type(), nullable=False, default=list
    )
    affected_services_json: Mapped[list[Any]] = mapped_column(
        _jsonb_type(), nullable=False, default=list
    )
    tags_json: Mapped[list[Any]] = mapped_column(_jsonb_type(), nullable=False, default=list)
    chroma_doc_ids_json: Mapped[list[Any]] = mapped_column(
        _jsonb_type(), nullable=False, default=list
    )
    raw_artifact_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("raw_artifacts.id", ondelete="SET NULL"), nullable=True
    )
    is_indexed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("idx_audit_incident_time", "incident_id", sa.desc("created_at")),
        Index("idx_audit_created_at", sa.desc("created_at")),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    incident_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True
    )
    actor_type: Mapped[AuditActorType] = mapped_column(
        _pg_enum(AuditActorType, "audit_actor_type"), nullable=False
    )
    actor_id: Mapped[str] = mapped_column(String(128), nullable=False)
    action: Mapped[str] = mapped_column(String(120), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(128), nullable=False)
    details_json: Mapped[dict[str, Any]] = mapped_column(
        _jsonb_type(), nullable=False, default=dict
    )
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    prev_hash: Mapped[str] = mapped_column(_char64_type(), nullable=False)
    entry_hash: Mapped[str] = mapped_column(_char64_type(), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class EvaluationRun(Base):
    __tablename__ = "evaluation_runs"
    __table_args__ = (
        CheckConstraint(
            "rca_match_score >= 0 AND rca_match_score <= 1",
            name="ck_eval_rca_match_range",
        ),
        CheckConstraint("detection_to_rca_seconds >= 0", name="ck_eval_detect_nonneg"),
        CheckConstraint("total_mttr_seconds >= 0", name="ck_eval_mttr_nonneg"),
        CheckConstraint("approval_wait_seconds >= 0", name="ck_eval_approval_nonneg"),
        Index("idx_eval_scenario", "scenario_id", "mode"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    scenario_id: Mapped[str] = mapped_column(String(64), nullable=False)
    mode: Mapped[EvaluationMode] = mapped_column(
        _pg_enum(EvaluationMode, "evaluation_mode"), nullable=False
    )
    incident_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True
    )
    ground_truth_rca: Mapped[str] = mapped_column(Text, nullable=False)
    predicted_rca: Mapped[str] = mapped_column(Text, nullable=False)
    rca_match_score: Mapped[float] = mapped_column(Numeric(4, 3), nullable=False)
    precision_at_1: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    detection_to_rca_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    total_mttr_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    approval_wait_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    recovery_success: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    details_json: Mapped[dict[str, Any]] = mapped_column(
        _jsonb_type(), nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
