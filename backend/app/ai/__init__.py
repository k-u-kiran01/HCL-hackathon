from __future__ import annotations

from typing import Any

from fastapi import FastAPI

from app.ai._compat import ServiceRegistry
from app.ai.llm.factory import get_llm_provider
from app.ai.rag.retriever import KnowledgeRetriever
from app.ai.service import InvestigationService
from app.api.routers.investigations import router as investigations_router


def _set_registry_attr(registry: Any, method_name: str, attr_name: str, value: Any) -> None:
    register_fn = getattr(registry, method_name, None)
    if callable(register_fn):
        register_fn(value)
    else:
        setattr(registry, attr_name, value)


def register(
    app: FastAPI,
    registry: ServiceRegistry,
    *,
    llm_provider: Any | None = None,
    retriever: Any | None = None,
    sync_mode: bool = False,
    backoff_seconds: tuple[float, ...] = (0.5, 1.5),
) -> InvestigationService:
    """Register Agent 2 (AI Investigation Engine) into Agent 1's FastAPI app & ServiceRegistry."""
    active_llm = llm_provider or get_llm_provider()
    active_retriever = retriever or KnowledgeRetriever()

    service = InvestigationService(
        llm_provider=active_llm,
        retriever=active_retriever,
        sse_broker=getattr(registry, "sse_broker", None),
        audit_logger=getattr(registry, "audit_logger", None),
        sync_mode=sync_mode,
        backoff_seconds=backoff_seconds,
    )

    _set_registry_attr(registry, "register_llm_provider", "llm_provider", active_llm)
    _set_registry_attr(registry, "register_vector_search", "vector_search", active_retriever)
    _set_registry_attr(registry, "register_investigation_trigger", "investigation_trigger", service)

    app.state.service_registry = registry
    app.state.investigation_service = service

    existing_paths = {getattr(route, "path", None) for route in app.routes}
    if "/api/v1/investigations/{run_id}" not in existing_paths:
        app.include_router(investigations_router)

    return service


__all__ = ["InvestigationService", "register"]
