from __future__ import annotations

from app.api.routers import (
    audit,
    auth,
    communications,
    evaluations,
    knowledge,
    remediations,
)
from app.core.registry import ServiceRegistry
from app.ops.audit.audit_service import AuditService
from app.ops.auth.auth_provider import JWTAuthProvider
from app.ops.deps import set_active_registry
from app.ops.exceptions import OpsDomainError, ops_domain_error_handler
from fastapi import FastAPI


def register(app: FastAPI, registry: ServiceRegistry) -> None:
    """Register Agent 3 authentication, audit logging, exception handlers, and REST routers."""
    set_active_registry(registry)

    auth_provider = JWTAuthProvider()
    audit_service = AuditService()

    if hasattr(registry, "register_auth_provider"):
        registry.register_auth_provider(auth_provider)
    else:
        registry.auth_provider = auth_provider  # type: ignore[attr-defined]

    if hasattr(registry, "register_audit_logger"):
        registry.register_audit_logger(audit_service)
    else:
        registry.audit_logger = audit_service  # type: ignore[attr-defined]

    app.add_exception_handler(OpsDomainError, ops_domain_error_handler)  # type: ignore[arg-type]

    app.include_router(auth.router)
    app.include_router(remediations.router)
    app.include_router(communications.router)
    app.include_router(knowledge.router)
    app.include_router(audit.router)
    app.include_router(evaluations.router)
