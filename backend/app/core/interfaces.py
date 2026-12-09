"""Canonical cross-agent Protocol interfaces preventing circular imports."""

from typing import Any, Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession


class AuthenticatedUser(Protocol):
    id: UUID
    email: str
    full_name: str
    role: str  # 'viewer' | 'responder' | 'approver' | 'admin'


class AuthProviderProtocol(Protocol):
    async def get_current_user(self, token: str, db: AsyncSession) -> AuthenticatedUser: ...
    def require_roles(self, *allowed_roles: str) -> Any: ...  # FastAPI Depends callable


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
