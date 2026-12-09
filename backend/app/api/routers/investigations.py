from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.ai._compat import NotFoundError, PaginatedResponse, ServiceRegistry, get_db
from app.repositories.investigation_repo import InvestigationRepository
from app.schemas.investigation import (
    EvidenceRead,
    InvestigationRunRead,
    RootCauseHypothesisRead,
    TriggerInvestigationRequest,
    TriggerInvestigationResponse,
)

router = APIRouter(prefix="/api/v1", tags=["investigations"])
_repo = InvestigationRepository()


def _require_roles(*allowed_roles: str) -> Any:
    """Resolve Agent 3 / Agent 1 AuthProvider dynamically at request time."""

    async def _dependency(request: Request, db: Any = Depends(get_db)) -> Any:
        registry: ServiceRegistry | None = getattr(request.app.state, "service_registry", None)
        auth_provider = getattr(registry, "auth_provider", None) if registry is not None else None

        override_user = getattr(request.state, "user", None)
        if override_user is not None:
            role = getattr(override_user, "role", None)
            if allowed_roles and role not in allowed_roles:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail={
                        "code": "FORBIDDEN",
                        "message": f"Role '{role}' is not authorized. Required: {list(allowed_roles)}",
                        "details": {},
                    },
                )
            return override_user

        if auth_provider is None:
            return None

        auth_header = request.headers.get("Authorization", "")
        token = ""
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()
        elif request.query_params.get("token"):
            token = request.query_params.get("token", "").strip()

        # If Agent 3's JWTAuthProvider is installed, enforce token & roles strictly
        provider_cls_name = type(auth_provider).__name__
        if provider_cls_name not in ("_FallbackStubAuthProvider", "StubAuthProvider"):
            if not token:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail={"code": "UNAUTHORIZED", "message": "Missing Bearer token.", "details": {}},
                )
            user = await auth_provider.get_current_user(token, db)
            role = getattr(user, "role", None)
            if allowed_roles and role not in allowed_roles:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail={
                        "code": "FORBIDDEN",
                        "message": f"Role '{role}' is not authorized. Required: {list(allowed_roles)}",
                        "details": {},
                    },
                )
            return user

        user = await auth_provider.get_current_user(token or "dev-admin", db)
        role = getattr(user, "role", None)
        if allowed_roles and role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "FORBIDDEN",
                    "message": f"Role '{role}' is not authorized. Required: {list(allowed_roles)}",
                    "details": {},
                },
            )
        return user

    return Depends(_dependency)


def _get_investigation_service(request: Request) -> Any:
    service = getattr(request.app.state, "investigation_service", None)
    if service is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "AI_SERVICE_UNAVAILABLE",
                "message": "InvestigationService is not registered on this application.",
                "details": {},
            },
        )
    return service


@router.post(
    "/incidents/{incident_id}/investigations",
    response_model=TriggerInvestigationResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def trigger_investigation(
    incident_id: UUID,
    payload: TriggerInvestigationRequest,
    request: Request,
    db: Any = Depends(get_db),
    _user: Any = _require_roles("responder", "approver", "admin"),
) -> TriggerInvestigationResponse:
    service = _get_investigation_service(request)
    run = await service.start_investigation_run(
        db=db,
        incident_id=incident_id,
        trigger_reason=payload.trigger_reason,
        feedback_text=payload.feedback_text,
        target_agents=list(payload.target_agents) if payload.target_agents else None,
    )
    return TriggerInvestigationResponse(
        investigation_run_id=run.id,
        incident_id=run.incident_id,
        run_number=run.run_number,
        status=run.status,
        langgraph_thread_id=run.langgraph_thread_id,
    )


@router.get(
    "/incidents/{incident_id}/investigations",
    response_model=PaginatedResponse[InvestigationRunRead],
)
async def list_incident_investigations(
    incident_id: UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Any = Depends(get_db),
    _user: Any = _require_roles("viewer", "responder", "approver", "admin"),
) -> PaginatedResponse[InvestigationRunRead]:
    incident = await _repo.get_incident(db, incident_id)
    if incident is None:
        raise NotFoundError(f"Incident '{incident_id}' not found.")

    runs, total = await _repo.list_runs_by_incident(db, incident_id, limit=limit, offset=offset)
    return PaginatedResponse[InvestigationRunRead](
        items=[InvestigationRunRead.model_validate(r) for r in runs],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/investigations/{run_id}",
    response_model=InvestigationRunRead,
)
async def get_investigation_run(
    run_id: UUID,
    db: Any = Depends(get_db),
    _user: Any = _require_roles("viewer", "responder", "approver", "admin"),
) -> InvestigationRunRead:
    run = await _repo.get_run_with_findings(db, run_id)
    if run is None:
        raise NotFoundError(f"Investigation run '{run_id}' not found.")
    return InvestigationRunRead.model_validate(run)


@router.get(
    "/incidents/{incident_id}/evidence",
    response_model=PaginatedResponse[EvidenceRead],
)
async def list_incident_evidence(
    incident_id: UUID,
    run_id: UUID | None = Query(default=None),
    source_type: str | None = Query(default=None),
    is_contradictory: bool | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Any = Depends(get_db),
    _user: Any = _require_roles("viewer", "responder", "approver", "admin"),
) -> PaginatedResponse[EvidenceRead]:
    incident = await _repo.get_incident(db, incident_id)
    if incident is None:
        raise NotFoundError(f"Incident '{incident_id}' not found.")

    items, total = await _repo.list_evidence_by_incident(
        db,
        incident_id,
        run_id=run_id,
        source_type=source_type,
        is_contradictory=is_contradictory,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse[EvidenceRead](
        items=[EvidenceRead.model_validate(e) for e in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/incidents/{incident_id}/hypotheses",
    response_model=PaginatedResponse[RootCauseHypothesisRead],
)
async def list_incident_hypotheses(
    incident_id: UUID,
    run_id: UUID | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Any = Depends(get_db),
    _user: Any = _require_roles("viewer", "responder", "approver", "admin"),
) -> PaginatedResponse[RootCauseHypothesisRead]:
    incident = await _repo.get_incident(db, incident_id)
    if incident is None:
        raise NotFoundError(f"Incident '{incident_id}' not found.")

    items, total = await _repo.list_hypotheses_by_incident(
        db,
        incident_id,
        run_id=run_id,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse[RootCauseHypothesisRead](
        items=[RootCauseHypothesisRead.model_validate(h) for h in items],
        total=total,
        limit=limit,
        offset=offset,
    )
