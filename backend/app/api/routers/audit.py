from __future__ import annotations

from uuid import UUID

from app.core.database import get_db
from app.ops.audit.audit_service import AuditService
from app.ops.auth.auth_provider import AuthenticatedUserData
from app.ops.deps import require_roles
from app.ops.exceptions import OpsDomainError
from app.repositories.ops_repo import OpsRepository
from app.schemas.ops import AuditLogEntryOut, AuditLogListResponse
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/api/v1", tags=["audit"])


@router.get("/audit", response_model=AuditLogListResponse)
async def list_global_audit_logs(
    actor_type: str | None = Query(default=None),
    action: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: AuthenticatedUserData = Depends(
        require_roles("viewer", "responder", "approver", "admin")
    ),
    db: AsyncSession = Depends(get_db),
) -> AuditLogListResponse:
    repo = OpsRepository()
    audit_service = AuditService(repo=repo)
    rows, total = await repo.list_audit_logs(
        db, actor_type=actor_type, action=action, limit=limit, offset=offset
    )
    chain_valid = await audit_service.verify_chain(db)
    return AuditLogListResponse(
        items=[AuditLogEntryOut.model_validate(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
        chain_valid=chain_valid,
    )


@router.get("/incidents/{incident_id}/audit", response_model=AuditLogListResponse)
async def list_incident_audit_logs(
    incident_id: UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: AuthenticatedUserData = Depends(
        require_roles("viewer", "responder", "approver", "admin")
    ),
    db: AsyncSession = Depends(get_db),
) -> AuditLogListResponse:
    repo = OpsRepository()
    incident = await repo.get_incident(db, incident_id)
    if incident is None:
        raise OpsDomainError(
            status_code=404,
            code="INCIDENT_NOT_FOUND",
            message=f"Incident {incident_id} not found.",
        )

    audit_service = AuditService(repo=repo)
    rows, total = await repo.list_audit_logs(
        db, incident_id=incident_id, limit=limit, offset=offset
    )
    chain_valid = await audit_service.verify_chain(db, incident_id=incident_id)
    return AuditLogListResponse(
        items=[AuditLogEntryOut.model_validate(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
        chain_valid=chain_valid,
    )
