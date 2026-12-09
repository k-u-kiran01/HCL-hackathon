from __future__ import annotations

import hashlib
import sys
import types
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Generic, Protocol, TypeVar
from uuid import UUID, uuid4

import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Ensure backend/ is on sys.path
BACKEND_ROOT = Path(__file__).resolve().parents[2]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


def _ensure_package(name: str) -> types.ModuleType:
    if name in sys.modules:
        return sys.modules[name]
    mod = types.ModuleType(name)
    rel = Path(*name.split("."))
    pkg_dir = BACKEND_ROOT / rel
    mod.__path__ = [str(pkg_dir)] if pkg_dir.exists() else []  # type: ignore[attr-defined]
    sys.modules[name] = mod
    return mod


def _install_agent1_stubs_if_absent() -> None:
    """Install contract-compliant stubs ONLY when Agent 1's modules are not yet on disk."""
    if (BACKEND_ROOT / "app" / "db" / "models.py").exists():
        return

    _ensure_package("app")
    _ensure_package("app.core")
    _ensure_package("app.db")
    _ensure_package("app.services")
    _ensure_package("app.fixtures")
    _ensure_package("app.schemas")

    # ---- app.core.config ----
    config_mod = types.ModuleType("app.core.config")

    class _Settings:
        APP_ENV = "test"
        JWT_SECRET_KEY = "test-secret-key-at-least-32-bytes-long!"
        JWT_EXPIRE_MINUTES = 480
        APPROVAL_TTL_MINUTES = 30
        CHROMA_HOST = "localhost"
        CHROMA_PORT = 8001
        EMBEDDING_PROVIDER = "mock"
        EMBEDDING_MODEL = "all-MiniLM-L6-v2"
        ARTIFACT_STORAGE_DIR = str(BACKEND_ROOT / ".test_artifacts")

    config_mod.settings = _Settings()  # type: ignore[attr-defined]
    sys.modules["app.core.config"] = config_mod

    # ---- app.core.database ----
    db_mod = types.ModuleType("app.core.database")

    async def _unconfigured_get_db():  # pragma: no cover
        raise RuntimeError("get_db must be overridden in test fixture")
        yield

    db_mod.get_db = _unconfigured_get_db  # type: ignore[attr-defined]
    sys.modules["app.core.database"] = db_mod

    # ---- app.core.interfaces ----
    iface_mod = types.ModuleType("app.core.interfaces")

    class AuthenticatedUser(Protocol):
        id: UUID
        email: str
        full_name: str
        role: str

    class AuthProviderProtocol(Protocol):
        async def get_current_user(
            self, token: str, db: AsyncSession
        ) -> AuthenticatedUser: ...
        def require_roles(self, *allowed_roles: str) -> Any: ...

    class SSEBrokerProtocol(Protocol):
        async def publish(
            self,
            incident_id: UUID,
            event_type: str,
            payload: dict[str, Any],
            actor: str = "system",
        ) -> dict[str, Any]: ...

    class AuditLoggerProtocol(Protocol):
        async def log(
            self,
            db: AsyncSession,
            *,
            actor_type: str,
            actor_id: str,
            action: str,
            resource_type: str,
            resource_id: str,
            incident_id: UUID | None = None,
            details: dict[str, Any] | None = None,
            ip_address: str | None = None,
        ) -> UUID: ...

    class InvestigationTriggerProtocol(Protocol):
        async def start_investigation(
            self,
            db: AsyncSession,
            incident_id: UUID,
            trigger_reason: str = "initial",
            feedback_text: str | None = None,
            target_agents: list[str] | None = None,
        ) -> UUID: ...

    class LLMProviderProtocol(Protocol):
        async def generate_structured(
            self,
            system_prompt: str,
            user_prompt: str,
            response_schema: type[Any],
            temperature: float = 0.1,
        ) -> Any: ...

    class VectorSearchProtocol(Protocol):
        async def search_knowledge(
            self,
            query: str,
            affected_services: list[str] | None = None,
            top_k: int = 4,
        ) -> list[dict[str, Any]]: ...

    iface_mod.AuthenticatedUser = AuthenticatedUser  # type: ignore[attr-defined]
    iface_mod.AuthProviderProtocol = AuthProviderProtocol  # type: ignore[attr-defined]
    iface_mod.SSEBrokerProtocol = SSEBrokerProtocol  # type: ignore[attr-defined]
    iface_mod.AuditLoggerProtocol = AuditLoggerProtocol  # type: ignore[attr-defined]
    iface_mod.InvestigationTriggerProtocol = InvestigationTriggerProtocol  # type: ignore[attr-defined]
    iface_mod.LLMProviderProtocol = LLMProviderProtocol  # type: ignore[attr-defined]
    iface_mod.VectorSearchProtocol = VectorSearchProtocol  # type: ignore[attr-defined]
    sys.modules["app.core.interfaces"] = iface_mod

    # ---- app.core.registry ----
    reg_mod = types.ModuleType("app.core.registry")

    class ServiceRegistry:
        def __init__(self) -> None:
            self.sse_broker: Any = None
            self.audit_logger: Any = None
            self.investigation_trigger: Any = None
            self.llm_provider: Any = None
            self.vector_search: Any = None
            self.auth_provider: Any = None

        def register_auth_provider(self, provider: Any) -> None:
            self.auth_provider = provider

        def register_audit_logger(self, logger: Any) -> None:
            self.audit_logger = logger

        def register_investigation_trigger(self, trigger: Any) -> None:
            self.investigation_trigger = trigger

        def register_llm_provider(self, provider: Any) -> None:
            self.llm_provider = provider

        def register_vector_search(self, searcher: Any) -> None:
            self.vector_search = searcher

        def register_sse_broker(self, broker: Any) -> None:
            self.sse_broker = broker

    reg_mod.ServiceRegistry = ServiceRegistry  # type: ignore[attr-defined]
    reg_mod.registry = ServiceRegistry()  # type: ignore[attr-defined]
    sys.modules["app.core.registry"] = reg_mod

    # ---- app.schemas.common ----
    common_mod = types.ModuleType("app.schemas.common")
    from pydantic import BaseModel

    T = TypeVar("T")

    class PaginatedResponse(BaseModel, Generic[T]):
        items: list[T]
        total: int
        limit: int
        offset: int

    class ErrorDetail(BaseModel):
        code: str
        message: str
        details: dict[str, Any] = {}
        request_id: str | None = None

    class ErrorResponse(BaseModel):
        error: ErrorDetail

    common_mod.PaginatedResponse = PaginatedResponse  # type: ignore[attr-defined]
    common_mod.ErrorResponse = ErrorResponse  # type: ignore[attr-defined]
    sys.modules["app.schemas.common"] = common_mod

    # ---- app.db.models ----
    models_mod = types.ModuleType("app.db.models")

    class Base(DeclarativeBase):
        pass

    def _utcnow() -> datetime:
        return datetime.now(timezone.utc)

    class User(Base):
        __tablename__ = "users"
        id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
        email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
        full_name: Mapped[str] = mapped_column(String(255), nullable=False)
        password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
        role: Mapped[str] = mapped_column(String(32), nullable=False, default="viewer")
        is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
        created_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=_utcnow
        )
        updated_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=_utcnow
        )

    class Service(Base):
        __tablename__ = "services"
        id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
        name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
        display_name: Mapped[str] = mapped_column(String(200), nullable=False)
        tier: Mapped[str] = mapped_column(String(16), nullable=False, default="tier1")
        owner_team: Mapped[str] = mapped_column(String(120), nullable=False)
        repository_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
        current_version: Mapped[str] = mapped_column(
            String(64), nullable=False, default="1.0.0"
        )
        replicas: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
        metadata_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
        created_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=_utcnow
        )
        updated_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=_utcnow
        )

    class RawArtifact(Base):
        __tablename__ = "raw_artifacts"
        id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
        artifact_type: Mapped[str] = mapped_column(String(64), nullable=False)
        content_type: Mapped[str] = mapped_column(
            String(120), nullable=False, default="application/json"
        )
        storage_path: Mapped[str] = mapped_column(
            String(500), unique=True, nullable=False
        )
        sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
        byte_size: Mapped[int] = mapped_column(Integer, nullable=False)
        metadata_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
        created_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=_utcnow
        )

    class Incident(Base):
        __tablename__ = "incidents"
        id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
        incident_key: Mapped[str] = mapped_column(
            String(32), unique=True, nullable=False
        )
        title: Mapped[str] = mapped_column(String(300), nullable=False)
        summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
        status: Mapped[str] = mapped_column(
            String(32), nullable=False, default="detected"
        )
        severity: Mapped[str] = mapped_column(
            String(16), nullable=False, default="sev2"
        )
        primary_service_id: Mapped[UUID | None] = mapped_column(
            Uuid, ForeignKey("services.id"), nullable=True
        )
        correlation_key: Mapped[str] = mapped_column(String(255), nullable=False)
        scenario_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
        version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
        detected_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=_utcnow
        )
        resolved_at: Mapped[datetime | None] = mapped_column(
            DateTime(timezone=True), nullable=True
        )
        mttr_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
        created_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=_utcnow
        )
        updated_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=_utcnow
        )

    class NormalizedEvent(Base):
        __tablename__ = "normalized_events"
        id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
        source_type: Mapped[str] = mapped_column(String(32), nullable=False)
        source_system: Mapped[str] = mapped_column(String(100), nullable=False)
        event_type: Mapped[str] = mapped_column(String(120), nullable=False)
        service_id: Mapped[UUID | None] = mapped_column(
            Uuid, ForeignKey("services.id"), nullable=True
        )
        service_name: Mapped[str] = mapped_column(String(120), nullable=False)
        severity: Mapped[str] = mapped_column(
            String(16), nullable=False, default="sev3"
        )
        occurred_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), nullable=False
        )
        trace_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
        deployment_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
        error_signature: Mapped[str | None] = mapped_column(String(255), nullable=True)
        message: Mapped[str] = mapped_column(Text, nullable=False)
        dedup_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
        payload_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
        raw_artifact_id: Mapped[UUID | None] = mapped_column(
            Uuid, ForeignKey("raw_artifacts.id"), nullable=True
        )
        created_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=_utcnow
        )

    class IncidentEvent(Base):
        __tablename__ = "incident_events"
        id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
        incident_id: Mapped[UUID] = mapped_column(
            Uuid, ForeignKey("incidents.id"), nullable=False
        )
        event_id: Mapped[UUID] = mapped_column(
            Uuid, ForeignKey("normalized_events.id"), nullable=False
        )
        correlation_reason: Mapped[str] = mapped_column(String(120), nullable=False)
        correlation_score: Mapped[float] = mapped_column(Numeric(4, 3), nullable=False)
        linked_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=_utcnow
        )

    class InvestigationRun(Base):
        __tablename__ = "investigation_runs"
        id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
        incident_id: Mapped[UUID] = mapped_column(
            Uuid, ForeignKey("incidents.id"), nullable=False
        )
        run_number: Mapped[int] = mapped_column(Integer, nullable=False)
        status: Mapped[str] = mapped_column(
            String(32), nullable=False, default="queued"
        )
        trigger_reason: Mapped[str] = mapped_column(
            String(32), nullable=False, default="initial"
        )
        feedback_text: Mapped[str | None] = mapped_column(Text, nullable=True)
        target_agents_json: Mapped[list] = mapped_column(
            JSON, nullable=False, default=list
        )
        langgraph_thread_id: Mapped[str] = mapped_column(String(128), nullable=False)
        started_at: Mapped[datetime | None] = mapped_column(
            DateTime(timezone=True), nullable=True
        )
        completed_at: Mapped[datetime | None] = mapped_column(
            DateTime(timezone=True), nullable=True
        )
        error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
        created_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=_utcnow
        )

    class Evidence(Base):
        __tablename__ = "evidence"
        id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
        incident_id: Mapped[UUID] = mapped_column(
            Uuid, ForeignKey("incidents.id"), nullable=False
        )
        investigation_run_id: Mapped[UUID] = mapped_column(
            Uuid, ForeignKey("investigation_runs.id"), nullable=False
        )
        discovered_by_agent: Mapped[str] = mapped_column(String(64), nullable=False)
        source_type: Mapped[str] = mapped_column(String(32), nullable=False)
        source_ref_id: Mapped[str] = mapped_column(String(255), nullable=False)
        raw_artifact_id: Mapped[UUID | None] = mapped_column(
            Uuid, ForeignKey("raw_artifacts.id"), nullable=True
        )
        title: Mapped[str] = mapped_column(String(300), nullable=False)
        excerpt: Mapped[str] = mapped_column(Text, nullable=False)
        metadata_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
        relevance_score: Mapped[float] = mapped_column(
            Numeric(4, 3), nullable=False, default=0.5
        )
        is_contradictory: Mapped[bool] = mapped_column(
            Boolean, nullable=False, default=False
        )
        created_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=_utcnow
        )

    class RootCauseHypothesis(Base):
        __tablename__ = "root_cause_hypotheses"
        id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
        incident_id: Mapped[UUID] = mapped_column(
            Uuid, ForeignKey("incidents.id"), nullable=False
        )
        investigation_run_id: Mapped[UUID] = mapped_column(
            Uuid, ForeignKey("investigation_runs.id"), nullable=False
        )
        rank: Mapped[int] = mapped_column(Integer, nullable=False)
        title: Mapped[str] = mapped_column(String(300), nullable=False)
        description: Mapped[str] = mapped_column(Text, nullable=False)
        confidence: Mapped[float] = mapped_column(Numeric(4, 3), nullable=False)
        confidence_basis: Mapped[str] = mapped_column(Text, nullable=False)
        supporting_evidence_ids_json: Mapped[list] = mapped_column(
            JSON, nullable=False, default=list
        )
        contradicting_evidence_ids_json: Mapped[list] = mapped_column(
            JSON, nullable=False, default=list
        )
        affected_service_ids_json: Mapped[list] = mapped_column(
            JSON, nullable=False, default=list
        )
        status: Mapped[str] = mapped_column(
            String(32), nullable=False, default="proposed"
        )
        created_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=_utcnow
        )

    class RemediationAction(Base):
        __tablename__ = "remediation_actions"
        id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
        incident_id: Mapped[UUID] = mapped_column(
            Uuid, ForeignKey("incidents.id"), nullable=False
        )
        investigation_run_id: Mapped[UUID] = mapped_column(
            Uuid, ForeignKey("investigation_runs.id"), nullable=False
        )
        hypothesis_id: Mapped[UUID] = mapped_column(
            Uuid, ForeignKey("root_cause_hypotheses.id"), nullable=False
        )
        action_type: Mapped[str] = mapped_column(String(64), nullable=False)
        target_service_id: Mapped[UUID] = mapped_column(
            Uuid, ForeignKey("services.id"), nullable=False
        )
        title: Mapped[str] = mapped_column(String(300), nullable=False)
        description: Mapped[str] = mapped_column(Text, nullable=False)
        parameters_json: Mapped[dict] = mapped_column(
            JSON, nullable=False, default=dict
        )
        parameters_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
        version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
        risk_level: Mapped[str] = mapped_column(
            String(16), nullable=False, default="medium"
        )
        rollback_plan_json: Mapped[dict] = mapped_column(
            JSON, nullable=False, default=dict
        )
        expected_impact: Mapped[str] = mapped_column(Text, nullable=False)
        policy_validation_status: Mapped[str] = mapped_column(
            String(16), nullable=False, default="pending"
        )
        policy_violations_json: Mapped[list] = mapped_column(
            JSON, nullable=False, default=list
        )
        status: Mapped[str] = mapped_column(
            String(32), nullable=False, default="proposed"
        )
        created_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=_utcnow
        )
        updated_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=_utcnow
        )

    class HumanApproval(Base):
        __tablename__ = "human_approvals"
        id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
        incident_id: Mapped[UUID] = mapped_column(
            Uuid, ForeignKey("incidents.id"), nullable=False
        )
        remediation_action_id: Mapped[UUID] = mapped_column(
            Uuid, ForeignKey("remediation_actions.id"), nullable=False
        )
        action_version: Mapped[int] = mapped_column(Integer, nullable=False)
        action_parameters_sha256: Mapped[str] = mapped_column(
            String(64), nullable=False
        )
        decision: Mapped[str] = mapped_column(String(16), nullable=False)
        decided_by_user_id: Mapped[UUID] = mapped_column(
            Uuid, ForeignKey("users.id"), nullable=False
        )
        rationale: Mapped[str] = mapped_column(Text, nullable=False)
        expires_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), nullable=False
        )
        decided_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=_utcnow
        )

    class ExecutionRun(Base):
        __tablename__ = "execution_runs"
        id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
        incident_id: Mapped[UUID] = mapped_column(
            Uuid, ForeignKey("incidents.id"), nullable=False
        )
        remediation_action_id: Mapped[UUID] = mapped_column(
            Uuid, ForeignKey("remediation_actions.id"), nullable=False
        )
        approval_id: Mapped[UUID] = mapped_column(
            Uuid, ForeignKey("human_approvals.id"), nullable=False
        )
        idempotency_key: Mapped[str] = mapped_column(
            String(128), unique=True, nullable=False
        )
        status: Mapped[str] = mapped_column(
            String(32), nullable=False, default="queued"
        )
        sandbox_target: Mapped[str] = mapped_column(String(200), nullable=False)
        command_summary: Mapped[str] = mapped_column(Text, nullable=False)
        stdout_artifact_id: Mapped[UUID | None] = mapped_column(
            Uuid, ForeignKey("raw_artifacts.id"), nullable=True
        )
        result_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
        started_at: Mapped[datetime | None] = mapped_column(
            DateTime(timezone=True), nullable=True
        )
        completed_at: Mapped[datetime | None] = mapped_column(
            DateTime(timezone=True), nullable=True
        )
        error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
        created_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=_utcnow
        )

    class RecoveryVerification(Base):
        __tablename__ = "recovery_verifications"
        id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
        incident_id: Mapped[UUID] = mapped_column(
            Uuid, ForeignKey("incidents.id"), nullable=False
        )
        execution_run_id: Mapped[UUID] = mapped_column(
            Uuid, ForeignKey("execution_runs.id"), nullable=False
        )
        status: Mapped[str] = mapped_column(
            String(32), nullable=False, default="pending"
        )
        checks_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
        metrics_snapshot_json: Mapped[dict] = mapped_column(
            JSON, nullable=False, default=dict
        )
        summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
        verified_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=_utcnow
        )

    class StakeholderUpdate(Base):
        __tablename__ = "stakeholder_updates"
        id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
        incident_id: Mapped[UUID] = mapped_column(
            Uuid, ForeignKey("incidents.id"), nullable=False
        )
        audience: Mapped[str] = mapped_column(String(32), nullable=False)
        channel: Mapped[str] = mapped_column(
            String(32), nullable=False, default="war_room"
        )
        title: Mapped[str] = mapped_column(String(300), nullable=False)
        body_markdown: Mapped[str] = mapped_column(Text, nullable=False)
        incident_status_at_time: Mapped[str] = mapped_column(String(32), nullable=False)
        generated_by: Mapped[str] = mapped_column(
            String(100), nullable=False, default="communication_agent"
        )
        created_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=_utcnow
        )

    class KnowledgeArticle(Base):
        __tablename__ = "knowledge_articles"
        id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
        incident_id: Mapped[UUID | None] = mapped_column(
            Uuid, ForeignKey("incidents.id"), nullable=True
        )
        title: Mapped[str] = mapped_column(String(300), nullable=False)
        summary: Mapped[str] = mapped_column(Text, nullable=False)
        root_cause_summary: Mapped[str] = mapped_column(Text, nullable=False)
        resolution_summary: Mapped[str] = mapped_column(Text, nullable=False)
        prevention_actions_json: Mapped[list] = mapped_column(
            JSON, nullable=False, default=list
        )
        affected_services_json: Mapped[list] = mapped_column(
            JSON, nullable=False, default=list
        )
        tags_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
        chroma_doc_ids_json: Mapped[list] = mapped_column(
            JSON, nullable=False, default=list
        )
        raw_artifact_id: Mapped[UUID | None] = mapped_column(
            Uuid, ForeignKey("raw_artifacts.id"), nullable=True
        )
        is_indexed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
        created_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=_utcnow
        )
        updated_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=_utcnow
        )

    class AuditLog(Base):
        __tablename__ = "audit_logs"
        id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
        incident_id: Mapped[UUID | None] = mapped_column(
            Uuid, ForeignKey("incidents.id"), nullable=True
        )
        actor_type: Mapped[str] = mapped_column(String(16), nullable=False)
        actor_id: Mapped[str] = mapped_column(String(128), nullable=False)
        action: Mapped[str] = mapped_column(String(120), nullable=False)
        resource_type: Mapped[str] = mapped_column(String(80), nullable=False)
        resource_id: Mapped[str] = mapped_column(String(128), nullable=False)
        details_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
        ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
        prev_hash: Mapped[str] = mapped_column(String(64), nullable=False)
        entry_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
        created_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=_utcnow
        )

    class EvaluationRun(Base):
        __tablename__ = "evaluation_runs"
        id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
        scenario_id: Mapped[str] = mapped_column(String(64), nullable=False)
        mode: Mapped[str] = mapped_column(String(32), nullable=False)
        incident_id: Mapped[UUID | None] = mapped_column(
            Uuid, ForeignKey("incidents.id"), nullable=True
        )
        ground_truth_rca: Mapped[str] = mapped_column(Text, nullable=False)
        predicted_rca: Mapped[str] = mapped_column(Text, nullable=False)
        rca_match_score: Mapped[float] = mapped_column(Numeric(4, 3), nullable=False)
        precision_at_1: Mapped[bool] = mapped_column(
            Boolean, nullable=False, default=False
        )
        detection_to_rca_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
        total_mttr_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
        approval_wait_seconds: Mapped[int] = mapped_column(
            Integer, nullable=False, default=0
        )
        recovery_success: Mapped[bool] = mapped_column(
            Boolean, nullable=False, default=False
        )
        details_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
        created_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), default=_utcnow
        )

    models_mod.Base = Base  # type: ignore[attr-defined]
    models_mod.User = User  # type: ignore[attr-defined]
    models_mod.Service = Service  # type: ignore[attr-defined]
    models_mod.RawArtifact = RawArtifact  # type: ignore[attr-defined]
    models_mod.Incident = Incident  # type: ignore[attr-defined]
    models_mod.NormalizedEvent = NormalizedEvent  # type: ignore[attr-defined]
    models_mod.IncidentEvent = IncidentEvent  # type: ignore[attr-defined]
    models_mod.InvestigationRun = InvestigationRun  # type: ignore[attr-defined]
    models_mod.Evidence = Evidence  # type: ignore[attr-defined]
    models_mod.RootCauseHypothesis = RootCauseHypothesis  # type: ignore[attr-defined]
    models_mod.RemediationAction = RemediationAction  # type: ignore[attr-defined]
    models_mod.HumanApproval = HumanApproval  # type: ignore[attr-defined]
    models_mod.ExecutionRun = ExecutionRun  # type: ignore[attr-defined]
    models_mod.RecoveryVerification = RecoveryVerification  # type: ignore[attr-defined]
    models_mod.StakeholderUpdate = StakeholderUpdate  # type: ignore[attr-defined]
    models_mod.KnowledgeArticle = KnowledgeArticle  # type: ignore[attr-defined]
    models_mod.AuditLog = AuditLog  # type: ignore[attr-defined]
    models_mod.EvaluationRun = EvaluationRun  # type: ignore[attr-defined]
    sys.modules["app.db.models"] = models_mod

    # ---- app.services.state_machine ----
    sm_mod = types.ModuleType("app.services.state_machine")

    VALID_TRANSITIONS: dict[str, set[str]] = {
        "detected": {"correlating", "investigating"},
        "correlating": {"investigating"},
        "investigating": {"investigating", "rca_ready"},
        "rca_ready": {"remediation_proposed"},
        "remediation_proposed": {"pending_approval"},
        "pending_approval": {"approved", "investigating"},
        "approved": {"executing", "investigating"},
        "executing": {"verifying_recovery", "investigating"},
        "verifying_recovery": {"resolved", "investigating"},
        "resolved": {"closed"},
        "closed": set(),
    }

    class IncidentStateMachine:
        @staticmethod
        async def transition(
            db: AsyncSession,
            incident: Any,
            target_status: str,
            *,
            actor: str = "system",
            sse_broker: Any = None,
            audit_logger: Any = None,
        ) -> Any:
            current = str(incident.status)
            if target_status not in VALID_TRANSITIONS.get(current, set()):
                from app.ops.exceptions import OpsDomainError

                raise OpsDomainError(
                    status_code=409,
                    code="INVALID_STATE_TRANSITION",
                    message=f"Cannot transition incident from '{current}' to '{target_status}'.",
                    details={
                        "current_status": current,
                        "requested_status": target_status,
                    },
                )
            incident.status = target_status
            incident.version += 1
            incident.updated_at = datetime.now(timezone.utc)
            await db.flush()
            if sse_broker is not None:
                await sse_broker.publish(
                    incident.id,
                    "incident.updated",
                    {
                        "incident_key": incident.incident_key,
                        "previous_status": current,
                        "status": target_status,
                        "severity": str(incident.severity),
                        "version": incident.version,
                    },
                    actor=actor,
                )
            return incident

    sm_mod.IncidentStateMachine = IncidentStateMachine  # type: ignore[attr-defined]
    sys.modules["app.services.state_machine"] = sm_mod

    # ---- app.services.artifact_service ----
    art_mod = types.ModuleType("app.services.artifact_service")

    class ArtifactService:
        stored_texts: dict[UUID, str] = {}

        async def store_text(
            self,
            db: AsyncSession,
            *,
            artifact_type: str,
            text: str,
            content_type: str = "text/plain",
            metadata: dict[str, Any] | None = None,
        ) -> RawArtifact:
            raw_bytes = text.encode("utf-8")
            sha = hashlib.sha256(raw_bytes).hexdigest()
            art_id = uuid4()
            self.stored_texts[art_id] = text
            art = RawArtifact(
                id=art_id,
                artifact_type=artifact_type,
                content_type=content_type,
                storage_path=f"test/{art_id}.txt",
                sha256_checksum=sha,
                byte_size=len(raw_bytes),
                metadata_json=metadata or {},
            )
            db.add(art)
            await db.flush()
            return art

    art_mod.ArtifactService = ArtifactService  # type: ignore[attr-defined]
    sys.modules["app.services.artifact_service"] = art_mod

    # ---- app.fixtures.sandbox_state ----
    sbx_mod = types.ModuleType("app.fixtures.sandbox_state")

    class SandboxStateStore:
        _shared_state: dict[str, Any] = {
            "services": {
                "checkout-service": {
                    "version": "v2.14.0",
                    "replicas": 3,
                    "error_rate_pct": 42.5,
                    "latency_p95_ms": 2400.0,
                    "resource_saturation_pct": 100.0,
                    "db_pool_active": 50,
                    "db_pool_max": 50,
                },
                "payment-gateway-proxy": {
                    "version": "v1.4.0",
                    "replicas": 2,
                    "error_rate_pct": 38.0,
                    "latency_p95_ms": 11800.0,
                    "resource_saturation_pct": 95.0,
                },
                "inventory-service": {
                    "version": "v1.9.0",
                    "replicas": 2,
                    "error_rate_pct": 22.0,
                    "latency_p95_ms": 980.0,
                    "resource_saturation_pct": 97.0,
                    "oom_kills": 3,
                },
                "auth-service": {
                    "version": "v3.1.0",
                    "replicas": 4,
                    "error_rate_pct": 99.1,
                    "latency_p95_ms": 4200.0,
                    "resource_saturation_pct": 96.0,
                },
            }
        }

        @classmethod
        def reset(cls) -> None:
            cls._shared_state = {
                "services": {
                    "checkout-service": {
                        "version": "v2.14.0",
                        "replicas": 3,
                        "error_rate_pct": 42.5,
                        "latency_p95_ms": 2400.0,
                        "resource_saturation_pct": 100.0,
                        "db_pool_active": 50,
                        "db_pool_max": 50,
                    },
                    "payment-gateway-proxy": {
                        "version": "v1.4.0",
                        "replicas": 2,
                        "error_rate_pct": 38.0,
                        "latency_p95_ms": 11800.0,
                        "resource_saturation_pct": 95.0,
                    },
                    "inventory-service": {
                        "version": "v1.9.0",
                        "replicas": 2,
                        "error_rate_pct": 22.0,
                        "latency_p95_ms": 980.0,
                        "resource_saturation_pct": 97.0,
                        "oom_kills": 3,
                    },
                    "auth-service": {
                        "version": "v3.1.0",
                        "replicas": 4,
                        "error_rate_pct": 99.1,
                        "latency_p95_ms": 4200.0,
                        "resource_saturation_pct": 96.0,
                    },
                }
            }

        def get_state(self) -> dict[str, Any]:
            return self._shared_state

        def get_service_metrics(
            self, service_name: str, scenario_id: str | None = None
        ) -> dict[str, Any]:
            return dict(self._shared_state["services"].get(service_name, {}))

    sbx_mod.SandboxStateStore = SandboxStateStore  # type: ignore[attr-defined]
    sys.modules["app.fixtures.sandbox_state"] = sbx_mod

    # ---- app.fixtures.scenarios ----
    scn_mod = types.ModuleType("app.fixtures.scenarios")
    scn_mod.SCENARIOS = {  # type: ignore[attr-defined]
        "SCN-01": {
            "ground_truth_rca": "Deployment dep-checkout-v2.14.0 introduced DB session leak exhausting orders-db connection pool",
            "expected_primary_service": "checkout-service",
            "expected_rca_keywords": [
                "pool",
                "checkout",
                "deploy",
                "orders-db",
                "leak",
            ],
            "expected_action_type": "rollback_deployment",
        },
        "SCN-02": {
            "ground_truth_rca": "payment-gateway-proxy latency storm exhausted order-service worker threads cascading 503s",
            "expected_primary_service": "payment-gateway-proxy",
            "expected_rca_keywords": [
                "payment",
                "timeout",
                "thread",
                "circuit",
                "order-service",
            ],
            "expected_action_type": "toggle_feature_flag",
        },
        "SCN-03": {
            "ground_truth_rca": "Config regression cfg-inv-cache-ttl-9999 disabled LRU eviction causing inventory-service OOMKills",
            "expected_primary_service": "inventory-service",
            "expected_rca_keywords": ["memory", "oom", "cache", "inventory", "lru"],
            "expected_action_type": "rollback_deployment",
        },
        "SCN-04": {
            "ground_truth_rca": "Credential-stuffing attack from 198.51.100.0/24 saturating auth-service CPU",
            "expected_primary_service": "auth-service",
            "expected_rca_keywords": [
                "credential",
                "auth",
                "198.51.100.0/24",
                "brute",
                "waf",
            ],
            "expected_action_type": "block_ip_range",
        },
    }
    sys.modules["app.fixtures.scenarios"] = scn_mod


_install_agent1_stubs_if_absent()

from app.core.config import settings
from app.core.database import get_db
from app.core.registry import ServiceRegistry
from app.db.models import (
    Base,
    Incident,
    InvestigationRun,
    RootCauseHypothesis,
    Service,
    User,
)
from app.fixtures.sandbox_state import SandboxStateStore
from app.ops import register as register_ops
from app.ops.auth.jwt_service import create_access_token, hash_password


@dataclass
class SpyInvestigationCall:
    incident_id: UUID
    trigger_reason: str
    feedback_text: str | None
    target_agents: list[str] | None


class SpyInvestigationTrigger:
    """Contract-compliant test double for Agent 2's InvestigationTriggerProtocol."""

    def __init__(self) -> None:
        self.calls: list[SpyInvestigationCall] = []

    async def start_investigation(
        self,
        db: AsyncSession,
        incident_id: UUID,
        trigger_reason: str = "initial",
        feedback_text: str | None = None,
        target_agents: list[str] | None = None,
    ) -> UUID:
        self.calls.append(
            SpyInvestigationCall(
                incident_id=incident_id,
                trigger_reason=trigger_reason,
                feedback_text=feedback_text,
                target_agents=target_agents,
            )
        )
        run_id = uuid4()
        from sqlalchemy import func, select

        count_stmt = (
            select(func.count())
            .select_from(InvestigationRun)
            .where(InvestigationRun.incident_id == incident_id)
        )
        existing_count = int((await db.execute(count_stmt)).scalar_one())
        run = InvestigationRun(
            id=run_id,
            incident_id=incident_id,
            run_number=existing_count + 1,
            status="completed" if trigger_reason == "manual" else "queued",
            trigger_reason=trigger_reason,
            feedback_text=feedback_text,
            target_agents_json=target_agents or [],
            langgraph_thread_id=f"inc-{incident_id}-run-{existing_count + 1}",
        )
        db.add(run)
        await db.flush()

        # When evaluation triggers an initial/manual investigation, seed deterministic grounded RCA
        if trigger_reason == "manual":
            inc = await db.get(Incident, incident_id)
            if inc is not None:
                svc = (
                    await db.get(Service, inc.primary_service_id)
                    if inc.primary_service_id
                    else None
                )
                svc_name = svc.name if svc else "checkout-service"
                hyp = RootCauseHypothesis(
                    id=uuid4(),
                    incident_id=inc.id,
                    investigation_run_id=run_id,
                    rank=1,
                    title=f"{svc_name}: {inc.summary[:120]}",
                    description=inc.summary
                    or f"Root cause identified for {inc.scenario_id}",
                    confidence=0.88,
                    confidence_basis="Heuristic score (uncalibrated): spy test fixture.",
                    supporting_evidence_ids_json=[],
                    contradicting_evidence_ids_json=[],
                    affected_service_ids_json=[str(svc.id)] if svc else [],
                    status="proposed",
                )
                db.add(hyp)
                inc.status = "rca_ready"
                await db.flush()

        return run_id


class FakeSSEBroker:
    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    async def publish(
        self,
        incident_id: UUID,
        event_type: str,
        payload: dict[str, Any],
        actor: str = "system",
    ) -> dict[str, Any]:
        evt = {
            "incident_id": str(incident_id),
            "event_type": event_type,
            "payload": payload,
            "actor": actor,
        }
        self.events.append(evt)
        return evt


class FakeLLMProvider:
    async def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[Any],
        temperature: float = 0.1,
    ) -> Any:
        # Let services exercise real deterministic fallback OR structured parse cleanly
        raise RuntimeError(
            "FakeLLMProvider triggers deterministic fallback in unit tests"
        )


class FakeChromaCollection:
    def __init__(self) -> None:
        self.records: dict[str, dict[str, Any]] = {}

    def upsert(
        self,
        *,
        ids: list[str],
        documents: list[str],
        embeddings: list[list[float]],
        metadatas: list[dict[str, Any]],
    ) -> None:
        for cid, doc, emb, meta in zip(ids, documents, embeddings, metadatas):
            self.records[cid] = {
                "document": doc,
                "embedding": emb,
                "metadata": meta,
            }


@pytest_asyncio.fixture
async def ops_env():
    """Fresh SQLite in-memory DB, FastAPI app with Agent 3 registered, and seeded test entities."""
    SandboxStateStore.reset()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        engine, expire_on_commit=False, class_=AsyncSession
    )

    async def override_get_db():
        async with session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    reg = ServiceRegistry()
    sse_broker = FakeSSEBroker()
    spy_trigger = SpyInvestigationTrigger()
    fake_llm = FakeLLMProvider()
    reg.register_sse_broker(sse_broker)
    reg.register_investigation_trigger(spy_trigger)
    reg.register_llm_provider(fake_llm)

    app = FastAPI()
    app.dependency_overrides[get_db] = override_get_db
    register_ops(app, reg)

    async with session_factory() as db:
        pw_hash = hash_password("warroom123")
        users = {
            "viewer": User(
                id=uuid4(),
                email="viewer@warroom.local",
                full_name="Viewer User",
                password_hash=pw_hash,
                role="viewer",
            ),
            "responder": User(
                id=uuid4(),
                email="responder@warroom.local",
                full_name="Responder User",
                password_hash=pw_hash,
                role="responder",
            ),
            "approver": User(
                id=uuid4(),
                email="approver@warroom.local",
                full_name="Approver User",
                password_hash=pw_hash,
                role="approver",
            ),
            "admin": User(
                id=uuid4(),
                email="admin@warroom.local",
                full_name="Admin User",
                password_hash=pw_hash,
                role="admin",
            ),
        }
        for u in users.values():
            db.add(u)

        services = {
            "checkout-service": Service(
                id=uuid4(),
                name="checkout-service",
                display_name="Checkout Service",
                tier="tier0",
                owner_team="payments",
                current_version="v2.14.0",
                replicas=3,
            ),
            "payment-gateway-proxy": Service(
                id=uuid4(),
                name="payment-gateway-proxy",
                display_name="Payment Gateway Proxy",
                tier="tier0",
                owner_team="payments",
                current_version="v1.4.0",
                replicas=2,
            ),
            "inventory-service": Service(
                id=uuid4(),
                name="inventory-service",
                display_name="Inventory Service",
                tier="tier1",
                owner_team="fulfillment",
                current_version="v1.9.0",
                replicas=2,
            ),
            "auth-service": Service(
                id=uuid4(),
                name="auth-service",
                display_name="Auth Service",
                tier="tier0",
                owner_team="identity",
                current_version="v3.1.0",
                replicas=4,
            ),
        }
        for s in services.values():
            db.add(s)

        await db.commit()

    tokens = {
        role: create_access_token(
            user_id=user.id,
            email=user.email,
            role=user.role,
            secret_key=settings.JWT_SECRET_KEY,
        )[0]
        for role, user in users.items()
    }

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield {
            "app": app,
            "client": client,
            "session_factory": session_factory,
            "registry": reg,
            "sse_broker": sse_broker,
            "spy_trigger": spy_trigger,
            "users": users,
            "tokens": tokens,
            "services": services,
        }

    await engine.dispose()


async def seed_rca_ready_incident(
    session_factory: async_sessionmaker[AsyncSession],
    service: Service,
    *,
    scenario_id: str = "SCN-01",
    incident_key: str = "INC-2026-0001",
    title: str = "DB Connection Pool Exhausted on checkout-service",
    hypothesis_title: str = "Deployment v2.14.0 leaked DB connections exhausting orders-db pool",
) -> tuple[Incident, InvestigationRun, RootCauseHypothesis]:
    async with session_factory() as db:
        inc = Incident(
            id=uuid4(),
            incident_key=incident_key,
            title=title,
            summary=hypothesis_title,
            status="rca_ready",
            severity="sev1",
            primary_service_id=service.id,
            correlation_key=f"{service.name}:{scenario_id}",
            scenario_id=scenario_id,
            version=1,
            detected_at=datetime.now(timezone.utc) - timedelta(seconds=45),
        )
        run = InvestigationRun(
            id=uuid4(),
            incident_id=inc.id,
            run_number=1,
            status="completed",
            trigger_reason="initial",
            langgraph_thread_id=f"inc-{inc.id}-run-1",
        )
        hyp = RootCauseHypothesis(
            id=uuid4(),
            incident_id=inc.id,
            investigation_run_id=run.id,
            rank=1,
            title=hypothesis_title,
            description=hypothesis_title,
            confidence=0.89,
            confidence_basis="Heuristic score (uncalibrated): 4 verified evidence items.",
            supporting_evidence_ids_json=[],
            contradicting_evidence_ids_json=[],
            affected_service_ids_json=[str(service.id)],
            status="proposed",
        )
        db.add(inc)
        db.add(run)
        db.add(hyp)
        await db.commit()
        return inc, run, hyp
