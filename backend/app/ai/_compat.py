"""Compatibility bridge to Agent 1 core modules with standalone contract fallbacks.

When Agent 1 (`app.core.*`, `app.db.models`, `app.schemas.common`, `app.services.state_machine`)
is merged into the repository, this module re-exports the canonical Agent 1 symbols directly.
When running standalone (e.g., on `feat/agent-2-ai-engine` before merge), it provides
contract-compliant fallbacks matching `01_CORE_BACKEND_AND_DATA.md` Section 6 & Section 8.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from typing import Any, Generic, Protocol, TypeVar
from uuid import UUID, uuid4

from fastapi import Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
try:
    from app.core.config import settings as _core_settings  # type: ignore[import-not-found]

    settings = _core_settings
except ImportError:

    class _FallbackSettings(BaseSettings):
        model_config = SettingsConfigDict(
            env_file=".env",
            env_file_encoding="utf-8",
            extra="ignore",
        )

        APP_ENV: str = "development"
        LLM_PROVIDER: str = "mock"
        LLM_MODEL: str = "gemini-2.5-flash"
        LLM_API_KEY: str = ""
        # Optional provider-specific fallback keys if user sets them in .env
        GEMINI_API_KEY: str = ""
        GOOGLE_API_KEY: str = ""
        OPENAI_API_KEY: str = ""
        ANTHROPIC_API_KEY: str = ""

        EMBEDDING_PROVIDER: str = "sentence_transformers"
        EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"
        CHROMA_HOST: str = "chromadb"
        CHROMA_PORT: int = 8001
        CHROMA_PERSIST_DIR: str | None = None
        DATABASE_URL: str = ""
        LOG_LEVEL: str = "INFO"

    settings = _FallbackSettings()


# ---------------------------------------------------------------------------
# Database session & ORM models availability
# ---------------------------------------------------------------------------
try:
    from app.core.database import AsyncSessionLocal, get_db  # type: ignore[import-not-found]
except ImportError:
    AsyncSessionLocal = None

    async def get_db(request: Request) -> AsyncIterator[Any]:
        session_factory = getattr(request.app.state, "db_session_factory", None)
        if session_factory is not None:
            async with session_factory() as session:
                yield session
            return
        db_store = getattr(request.app.state, "in_memory_db", None)
        yield db_store


try:
    from app.db import models as db_models  # type: ignore[import-not-found]

    HAS_CORE_DB_MODELS = True
except ImportError:
    db_models = None
    HAS_CORE_DB_MODELS = False


# ---------------------------------------------------------------------------
# Canonical Cross-Agent Protocols (Section 8 of 01_CORE_BACKEND_AND_DATA.md)
# ---------------------------------------------------------------------------
try:
    from app.core.interfaces import (  # type: ignore[import-not-found]
        AuditLoggerProtocol,
        AuthenticatedUser,
        AuthProviderProtocol,
        InvestigationTriggerProtocol,
        LLMProviderProtocol,
        SSEBrokerProtocol,
        VectorSearchProtocol,
    )
except ImportError:

    class AuthenticatedUser(Protocol):
        id: UUID
        email: str
        full_name: str
        role: str

    class AuthProviderProtocol(Protocol):
        async def get_current_user(self, token: str, db: Any) -> AuthenticatedUser: ...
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
            db: Any,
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
            db: Any,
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


# ---------------------------------------------------------------------------
# Common Schemas (ErrorResponse, PaginatedResponse)
# ---------------------------------------------------------------------------
T = TypeVar("T")

try:
    from app.schemas.common import ErrorDetail, ErrorResponse, PaginatedResponse  # type: ignore[import-not-found]
except ImportError:

    class ErrorDetail(BaseModel):
        code: str
        message: str
        details: dict[str, Any] = Field(default_factory=dict)
        request_id: str | None = None

    class ErrorResponse(BaseModel):
        error: ErrorDetail

    class PaginatedResponse(BaseModel, Generic[T]):
        items: list[T]
        total: int
        limit: int
        offset: int


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------
try:
    from app.core.exceptions import (  # type: ignore[import-not-found]
        ConflictError,
        InvalidStateTransitionError,
        NotFoundError,
    )
except ImportError:

    class NotFoundError(HTTPException):
        def __init__(self, message: str = "Resource not found", details: dict[str, Any] | None = None):
            super().__init__(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "NOT_FOUND", "message": message, "details": details or {}},
            )

    class ConflictError(HTTPException):
        def __init__(
            self,
            code: str = "CONFLICT",
            message: str = "Conflict",
            details: dict[str, Any] | None = None,
        ):
            super().__init__(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": code, "message": message, "details": details or {}},
            )

    class InvalidStateTransitionError(ConflictError):
        def __init__(self, current_status: str, requested_status: str):
            super().__init__(
                code="INVALID_STATE_TRANSITION",
                message=f"Cannot transition incident from '{current_status}' to '{requested_status}'.",
                details={"current_status": current_status, "requested_status": requested_status},
            )


# ---------------------------------------------------------------------------
# Fallback Registry & No-Op Doubles
# ---------------------------------------------------------------------------
class _FallbackUser:
    def __init__(
        self,
        id: UUID | None = None,
        email: str = "admin@warroom.local",
        full_name: str = "Dev Admin",
        role: str = "admin",
    ):
        self.id = id or UUID("00000000-0000-0000-0000-000000000001")
        self.email = email
        self.full_name = full_name
        self.role = role


class _FallbackStubAuthProvider:
    async def get_current_user(self, token: str, db: Any) -> _FallbackUser:
        return _FallbackUser()

    def require_roles(self, *allowed_roles: str) -> Any:
        async def _dep(request: Request) -> _FallbackUser:
            override_user = getattr(request.state, "user", None)
            if override_user is not None:
                if allowed_roles and getattr(override_user, "role", None) not in allowed_roles:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail=f"Requires one of roles: {allowed_roles}",
                    )
                return override_user
            return _FallbackUser()

        return Depends(_dep)


class _FallbackNoOpSSEBroker:
    def __init__(self) -> None:
        self.published_events: list[dict[str, Any]] = []
        self._seq: dict[UUID, int] = {}

    async def publish(
        self,
        incident_id: UUID,
        event_type: str,
        payload: dict[str, Any],
        actor: str = "system",
    ) -> dict[str, Any]:
        seq = self._seq.get(incident_id, 0) + 1
        self._seq[incident_id] = seq
        envelope = {
            "event_id": f"{incident_id}:{seq}",
            "event_type": event_type,
            "incident_id": str(incident_id),
            "sequence_no": seq,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "actor": actor,
            "payload": payload,
        }
        self.published_events.append(envelope)
        return envelope


class _FallbackNoOpAuditLogger:
    def __init__(self) -> None:
        self.entries: list[dict[str, Any]] = []

    async def log(
        self,
        db: Any,
        *,
        actor_type: str,
        actor_id: str,
        action: str,
        resource_type: str,
        resource_id: str,
        incident_id: UUID | None = None,
        details: dict[str, Any] | None = None,
        ip_address: str | None = None,
    ) -> UUID:
        entry_id = uuid4()
        self.entries.append(
            {
                "id": entry_id,
                "incident_id": incident_id,
                "actor_type": actor_type,
                "actor_id": actor_id,
                "action": action,
                "resource_type": resource_type,
                "resource_id": resource_id,
                "details": details or {},
                "ip_address": ip_address,
            }
        )
        return entry_id


try:
    from app.core.registry import ServiceRegistry  # type: ignore[import-not-found]
except ImportError:

    class ServiceRegistry:
        def __init__(self) -> None:
            self.sse_broker: SSEBrokerProtocol = _FallbackNoOpSSEBroker()
            self.audit_logger: AuditLoggerProtocol = _FallbackNoOpAuditLogger()
            self.auth_provider: AuthProviderProtocol = _FallbackStubAuthProvider()
            self.investigation_trigger: InvestigationTriggerProtocol | None = None
            self.llm_provider: LLMProviderProtocol | None = None
            self.vector_search: VectorSearchProtocol | None = None

        def register_sse_broker(self, broker: SSEBrokerProtocol) -> None:
            self.sse_broker = broker

        def register_audit_logger(self, audit: AuditLoggerProtocol) -> None:
            self.audit_logger = audit

        def register_auth_provider(self, auth: AuthProviderProtocol) -> None:
            self.auth_provider = auth

        def register_investigation_trigger(self, trigger: InvestigationTriggerProtocol) -> None:
            self.investigation_trigger = trigger

        def register_llm_provider(self, provider: LLMProviderProtocol) -> None:
            self.llm_provider = provider

        def register_vector_search(self, searcher: VectorSearchProtocol) -> None:
            self.vector_search = searcher


# ---------------------------------------------------------------------------
# Incident State Machine
# ---------------------------------------------------------------------------
try:
    from app.services.state_machine import IncidentStateMachine  # type: ignore[import-not-found]
except ImportError:

    _ALLOWED_TRANSITIONS: dict[str, set[str]] = {
        "detected": {"correlating", "investigating"},
        "correlating": {"investigating"},
        "investigating": {"investigating", "rca_ready"},
        "rca_ready": {"remediation_proposed", "investigating"},
        "remediation_proposed": {"pending_approval", "investigating"},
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
            db: Any,
            incident: Any,
            target_status: str,
            actor: str = "system",
            sse_broker: SSEBrokerProtocol | None = None,
            audit_logger: AuditLoggerProtocol | None = None,
        ) -> Any:
            current = getattr(incident, "status", "detected")
            allowed = _ALLOWED_TRANSITIONS.get(current, set())
            if target_status not in allowed:
                raise InvalidStateTransitionError(current, target_status)
            previous = current
            incident.status = target_status
            incident.version = int(getattr(incident, "version", 1)) + 1
            if sse_broker is not None:
                await sse_broker.publish(
                    incident.id,
                    "incident.updated",
                    {
                        "incident_key": getattr(incident, "incident_key", str(incident.id)),
                        "previous_status": previous,
                        "status": target_status,
                        "severity": getattr(incident, "severity", "sev2"),
                        "version": incident.version,
                    },
                    actor=actor,
                )
            if audit_logger is not None:
                await audit_logger.log(
                    db,
                    actor_type="agent" if "agent" in actor else "system",
                    actor_id=actor,
                    action=f"incident.transition.{target_status}",
                    resource_type="incident",
                    resource_id=str(incident.id),
                    incident_id=incident.id,
                    details={"previous_status": previous, "new_status": target_status},
                )
            return incident
