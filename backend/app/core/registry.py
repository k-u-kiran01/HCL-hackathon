"""Lightweight ServiceRegistry holding cross-agent Protocol implementations."""

from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid5, NAMESPACE_DNS

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.interfaces import (
    AuditLoggerProtocol,
    AuthenticatedUser,
    AuthProviderProtocol,
    InvestigationTriggerProtocol,
    LLMProviderProtocol,
    SSEBrokerProtocol,
    VectorSearchProtocol,
)
from app.core.logging import get_logger

logger = get_logger(__name__)

VIEWER_ROLES: tuple[str, ...] = ("viewer", "responder", "approver", "admin")
RESPONDER_ROLES: tuple[str, ...] = ("responder", "approver", "admin")
APPROVER_ROLES: tuple[str, ...] = ("approver", "admin")
ADMIN_ROLES: tuple[str, ...] = ("admin",)


@dataclass(slots=True)
class StubUser:
    """Development stub user returned when Agent 3 JWTAuthProvider is not registered."""

    id: UUID
    email: str
    full_name: str
    role: str


_STUB_USERS: dict[str, StubUser] = {
    "dev-viewer": StubUser(
        id=uuid5(NAMESPACE_DNS, "viewer@warroom.local"),
        email="viewer@warroom.local",
        full_name="War Room Viewer (Stub)",
        role="viewer",
    ),
    "dev-responder": StubUser(
        id=uuid5(NAMESPACE_DNS, "responder@warroom.local"),
        email="responder@warroom.local",
        full_name="War Room Responder (Stub)",
        role="responder",
    ),
    "dev-approver": StubUser(
        id=uuid5(NAMESPACE_DNS, "approver@warroom.local"),
        email="approver@warroom.local",
        full_name="War Room Approver (Stub)",
        role="approver",
    ),
    "dev-admin": StubUser(
        id=uuid5(NAMESPACE_DNS, "admin@warroom.local"),
        email="admin@warroom.local",
        full_name="War Room Admin (Stub)",
        role="admin",
    ),
}


class StubAuthProvider:
    """Fallback AuthProvider active ONLY in development/test before Agent 3 registers."""

    def __init__(self) -> None:
        self._warned = False

    async def get_current_user(self, token: str, db: AsyncSession) -> AuthenticatedUser:
        settings = get_settings()
        if settings.APP_ENV not in ("development", "test"):
            raise UnauthorizedError("Authentication provider is not configured")

        if not self._warned:
            logger.warning(
                "StubAuthProvider is active (APP_ENV=%s). Register Agent 3 JWTAuthProvider for production.",
                settings.APP_ENV,
            )
            self._warned = True

        normalized = token.strip()
        if normalized == "":
            return _STUB_USERS["dev-admin"]
        if normalized in _STUB_USERS:
            return _STUB_USERS[normalized]
        raise UnauthorizedError("Invalid development bearer token")

    def require_roles(self, *allowed_roles: str) -> Any:
        async def _dep(
            request: Request,
            db: AsyncSession = Depends(get_db),
        ) -> AuthenticatedUser:
            token = _extract_bearer_or_query_token(request)
            user = await self.get_current_user(token, db)
            if allowed_roles and user.role not in allowed_roles:
                raise ForbiddenError(
                    f"Role '{user.role}' is not permitted; requires one of {list(allowed_roles)}"
                )
            return user

        return _dep


class NoOpSSEBroker:
    """Fallback SSE broker when none is registered."""

    async def publish(
        self,
        incident_id: UUID,
        event_type: str,
        payload: dict[str, Any],
        actor: str = "system",
    ) -> dict[str, Any]:
        logger.debug("NoOpSSEBroker.publish(%s, %s)", incident_id, event_type)
        return {
            "event_id": f"{incident_id}:0",
            "event_type": event_type,
            "incident_id": str(incident_id),
            "sequence_no": 0,
            "actor": actor,
            "payload": payload,
        }


class NoOpAuditLogger:
    """Fallback AuditLogger until Agent 3 registers hash-chained AuditService."""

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
    ) -> UUID:
        logger.info(
            "NoOpAuditLogger: actor=%s:%s action=%s resource=%s:%s",
            actor_type,
            actor_id,
            action,
            resource_type,
            resource_id,
        )
        return uuid5(
            NAMESPACE_DNS,
            f"audit:{actor_type}:{actor_id}:{action}:{resource_type}:{resource_id}",
        )


class NoOpInvestigationTrigger:
    """Fallback InvestigationTrigger until Agent 2 registers LangGraph orchestrator."""

    async def start_investigation(
        self,
        db: AsyncSession,
        incident_id: UUID,
        trigger_reason: str = "initial",
        feedback_text: str | None = None,
        target_agents: list[str] | None = None,
    ) -> UUID:
        logger.info(
            "NoOpInvestigationTrigger: incident=%s reason=%s target_agents=%s",
            incident_id,
            trigger_reason,
            target_agents,
        )
        return uuid5(NAMESPACE_DNS, f"inv:{incident_id}:{trigger_reason}")


class NoOpLLMProvider:
    """Fallback LLMProvider until Agent 2 registers concrete provider."""

    async def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[Any],
        temperature: float = 0.1,
    ) -> Any:
        raise NotImplementedError("LLMProvider is not registered")


class NoOpVectorSearch:
    """Fallback VectorSearch until Agent 2 registers ChromaDB retriever."""

    async def search_knowledge(
        self,
        query: str,
        affected_services: list[str] | None = None,
        top_k: int = 4,
    ) -> list[dict[str, Any]]:
        logger.info("NoOpVectorSearch.search_knowledge(query=%s)", query)
        return []


class ServiceRegistry:
    """Singleton registry holding cross-agent service implementations."""

    def __init__(self) -> None:
        self.reset_defaults()

    def reset_defaults(self) -> None:
        self.sse_broker: SSEBrokerProtocol = NoOpSSEBroker()
        self.audit_logger: AuditLoggerProtocol = NoOpAuditLogger()
        self.investigation_trigger: InvestigationTriggerProtocol = NoOpInvestigationTrigger()
        self.llm_provider: LLMProviderProtocol = NoOpLLMProvider()
        self.vector_search: VectorSearchProtocol = NoOpVectorSearch()
        self.auth_provider: AuthProviderProtocol = StubAuthProvider()
        self._has_custom_auth = False

    def register_sse_broker(self, broker: SSEBrokerProtocol) -> None:
        self.sse_broker = broker

    def register_audit_logger(self, audit_logger: AuditLoggerProtocol) -> None:
        self.audit_logger = audit_logger

    def register_investigation_trigger(self, trigger: InvestigationTriggerProtocol) -> None:
        self.investigation_trigger = trigger

    def register_llm_provider(self, provider: LLMProviderProtocol) -> None:
        self.llm_provider = provider

    def register_vector_search(self, searcher: VectorSearchProtocol) -> None:
        self.vector_search = searcher

    def register_auth_provider(self, auth_provider: AuthProviderProtocol) -> None:
        self.auth_provider = auth_provider
        self._has_custom_auth = True

    @property
    def has_custom_auth(self) -> bool:
        return self._has_custom_auth


registry = ServiceRegistry()


def _extract_bearer_or_query_token(request: Request) -> str:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    query_token = request.query_params.get("token", "").strip()
    if query_token:
        return query_token
    return ""


def require_roles(*allowed_roles: str) -> Any:
    """Dynamic FastAPI dependency delegating to the currently registered AuthProvider."""

    async def _dependency(
        request: Request,
        db: AsyncSession = Depends(get_db),
    ) -> AuthenticatedUser:
        token = _extract_bearer_or_query_token(request)
        if registry.has_custom_auth and not token:
            raise UnauthorizedError("Missing authentication token")
        user = await registry.auth_provider.get_current_user(token, db)
        if allowed_roles and user.role not in allowed_roles:
            raise ForbiddenError(
                f"Role '{user.role}' is not permitted; requires one of {list(allowed_roles)}"
            )
        return user

    return _dependency


def require_ingest_auth() -> Any:
    """Allow either responder+ JWT auth or X-API-Key machine ingestion key."""

    async def _dependency(
        request: Request,
        db: AsyncSession = Depends(get_db),
    ) -> AuthenticatedUser | str:
        api_key = request.headers.get("X-API-Key")
        if api_key is not None:
            settings = get_settings()
            if api_key == settings.INGESTION_API_KEY and settings.INGESTION_API_KEY:
                return "api_key_ingestor"
            raise UnauthorizedError("Invalid ingestion API key")

        token = _extract_bearer_or_query_token(request)
        if registry.has_custom_auth and not token:
            raise UnauthorizedError("Missing authentication token or X-API-Key")
        user = await registry.auth_provider.get_current_user(token, db)
        if user.role not in RESPONDER_ROLES:
            raise ForbiddenError(
                f"Role '{user.role}' cannot ingest events; requires responder or higher"
            )
        return user

    return _dependency
