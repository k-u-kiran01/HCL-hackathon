from __future__ import annotations

from typing import Any

from app.core.database import get_db
from app.core.interfaces import (
    AuditLoggerProtocol,
    InvestigationTriggerProtocol,
    LLMProviderProtocol,
    SSEBrokerProtocol,
    VectorSearchProtocol,
)
from app.core.registry import ServiceRegistry
from app.core.registry import registry as default_registry
from app.ops.audit.audit_service import AuditService
from app.ops.auth.auth_provider import AuthenticatedUserData, JWTAuthProvider
from app.ops.exceptions import OpsDomainError
from fastapi import Depends, Header, Query
from sqlalchemy.ext.asyncio import AsyncSession

_active_registry: ServiceRegistry | None = None
_default_auth_provider = JWTAuthProvider()
_default_audit_service = AuditService()


def set_active_registry(reg: ServiceRegistry) -> None:
    global _active_registry
    _active_registry = reg


def get_registry() -> ServiceRegistry:
    if _active_registry is not None:
        return _active_registry
    return default_registry


def get_auth_provider() -> JWTAuthProvider:
    reg = get_registry()
    provider = getattr(reg, "auth_provider", None)
    if isinstance(provider, JWTAuthProvider):
        return provider
    return _default_auth_provider


def get_audit_logger() -> AuditLoggerProtocol:
    reg = get_registry()
    logger = getattr(reg, "audit_logger", None)
    if logger is not None and hasattr(logger, "verify_chain"):
        return logger
    return _default_audit_service


def get_sse_broker() -> SSEBrokerProtocol:
    reg = get_registry()
    return reg.sse_broker


def get_investigation_trigger() -> InvestigationTriggerProtocol:
    reg = get_registry()
    return reg.investigation_trigger


def get_llm_provider() -> LLMProviderProtocol | None:
    reg = get_registry()
    return getattr(reg, "llm_provider", None)


def get_vector_search() -> VectorSearchProtocol | None:
    reg = get_registry()
    return getattr(reg, "vector_search", None)


def require_roles(*allowed_roles: str) -> Any:
    async def _dependency(
        authorization: str | None = Header(default=None),
        token: str | None = Query(default=None),
        db: AsyncSession = Depends(get_db),
    ) -> AuthenticatedUserData:
        provider = get_auth_provider()
        raw_token = provider.extract_token(authorization, token)
        user = await provider.get_current_user(raw_token, db)
        if allowed_roles and user.role not in allowed_roles:
            raise OpsDomainError(
                status_code=403,
                code="FORBIDDEN",
                message=(
                    f"Role '{user.role}' is not authorized for this action. "
                    f"Allowed roles: {', '.join(allowed_roles)}."
                ),
                details={"user_role": user.role, "allowed_roles": list(allowed_roles)},
            )
        return user

    return _dependency
