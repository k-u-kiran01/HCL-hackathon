from __future__ import annotations

from uuid import UUID

from app.core.database import get_db
from app.ops.auth.auth_provider import AuthenticatedUserData
from app.ops.comms.comms_service import CommsService
from app.ops.deps import (
    get_audit_logger,
    get_llm_provider,
    get_sse_broker,
    require_roles,
)
from app.ops.exceptions import OpsDomainError
from app.repositories.ops_repo import OpsRepository
from app.schemas.common import PaginatedResponse
from app.schemas.ops import GenerateCommRequest, StakeholderUpdateOut
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/api/v1/incidents", tags=["communications"])


@router.get(
    "/{incident_id}/communications",
    response_model=PaginatedResponse[StakeholderUpdateOut],
)
async def list_communications(
    incident_id: UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: AuthenticatedUserData = Depends(
        require_roles("viewer", "responder", "approver", "admin")
    ),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[StakeholderUpdateOut]:
    repo = OpsRepository()
    incident = await repo.get_incident(db, incident_id)
    if incident is None:
        raise OpsDomainError(
            status_code=404,
            code="INCIDENT_NOT_FOUND",
            message=f"Incident {incident_id} not found.",
        )

    rows = await repo.list_stakeholder_updates(db, incident_id)
    page = rows[offset : offset + limit]
    return PaginatedResponse(
        items=[StakeholderUpdateOut.model_validate(r) for r in page],
        total=len(rows),
        limit=limit,
        offset=offset,
    )


@router.post(
    "/{incident_id}/communications/generate",
    response_model=StakeholderUpdateOut,
    status_code=201,
)
async def generate_communication(
    incident_id: UUID,
    req: GenerateCommRequest,
    request: Request,
    user: AuthenticatedUserData = Depends(
        require_roles("responder", "approver", "admin")
    ),
    db: AsyncSession = Depends(get_db),
) -> StakeholderUpdateOut:
    service = CommsService(llm_provider=get_llm_provider())
    saved = await service.generate_update(
        db,
        incident_id=incident_id,
        req=req,
        user=user,
        sse_broker=get_sse_broker(),
        audit_logger=get_audit_logger(),
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    return StakeholderUpdateOut.model_validate(saved)
