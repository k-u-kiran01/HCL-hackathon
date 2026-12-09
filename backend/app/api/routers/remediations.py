from __future__ import annotations

from uuid import UUID

from app.core.database import get_db
from app.ops.auth.auth_provider import AuthenticatedUserData
from app.ops.deps import (
    get_audit_logger,
    get_investigation_trigger,
    get_llm_provider,
    get_sse_broker,
    require_roles,
)
from app.ops.exceptions import OpsDomainError
from app.ops.remediation.approval_service import ApprovalService
from app.ops.remediation.remediation_agent import RemediationAgent
from app.ops.remediation.sandbox_executor import SandboxExecutor
from app.repositories.ops_repo import OpsRepository
from app.schemas.common import PaginatedResponse
from app.schemas.remediation import (
    ApproveRemediationRequest,
    ExecuteRemediationRequest,
    ExecuteRemediationResponse,
    ExecutionRunOut,
    HumanApprovalOut,
    ProposeRemediationRequest,
    RecoveryVerificationOut,
    RejectRemediationRequest,
    RemediationActionOut,
)
from fastapi import APIRouter, Body, Depends, Header, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/api/v1", tags=["remediations"])


def _to_action_out(
    action,
    *,
    service_name: str | None,
    approvals: list,
    emails_by_uid: dict[UUID, str],
) -> RemediationActionOut:
    return RemediationActionOut(
        id=action.id,
        incident_id=action.incident_id,
        investigation_run_id=action.investigation_run_id,
        hypothesis_id=action.hypothesis_id,
        action_type=str(action.action_type),  # type: ignore[arg-type]
        target_service_id=action.target_service_id,
        target_service_name=service_name,
        title=action.title,
        description=action.description,
        parameters_json=dict(action.parameters_json or {}),
        parameters_sha256=action.parameters_sha256,
        version=action.version,
        risk_level=str(action.risk_level),  # type: ignore[arg-type]
        rollback_plan_json=dict(action.rollback_plan_json or {}),
        expected_impact=action.expected_impact,
        policy_validation_status=str(action.policy_validation_status),  # type: ignore[arg-type]
        policy_violations_json=list(action.policy_violations_json or []),
        status=str(action.status),  # type: ignore[arg-type]
        approvals=[
            HumanApprovalOut(
                id=a.id,
                remediation_action_id=a.remediation_action_id,
                action_version=a.action_version,
                action_parameters_sha256=a.action_parameters_sha256,
                decision=str(a.decision),  # type: ignore[arg-type]
                decided_by_user_id=a.decided_by_user_id,
                decided_by_email=emails_by_uid.get(a.decided_by_user_id),
                rationale=a.rationale,
                expires_at=a.expires_at,
                decided_at=a.decided_at,
            )
            for a in approvals
        ],
        created_at=action.created_at,
    )


@router.post(
    "/incidents/{incident_id}/remediations/propose",
    response_model=list[RemediationActionOut],
    status_code=201,
)
async def propose_remediations(
    incident_id: UUID,
    request: Request,
    req: ProposeRemediationRequest = Body(default_factory=ProposeRemediationRequest),
    user: AuthenticatedUserData = Depends(
        require_roles("responder", "approver", "admin")
    ),
    db: AsyncSession = Depends(get_db),
) -> list[RemediationActionOut]:
    repo = OpsRepository()
    agent = RemediationAgent(llm_provider=get_llm_provider(), repo=repo)
    actions = await agent.propose_remediations(
        db,
        incident_id=incident_id,
        hypothesis_id=req.hypothesis_id,
        actor_id=user.email,
        sse_broker=get_sse_broker(),
        audit_logger=get_audit_logger(),
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()

    services = {s.id: s.name for s in await repo.list_services(db)}
    return [
        _to_action_out(
            a,
            service_name=services.get(a.target_service_id),
            approvals=[],
            emails_by_uid={},
        )
        for a in actions
    ]


@router.get(
    "/incidents/{incident_id}/remediations",
    response_model=PaginatedResponse[RemediationActionOut],
)
async def list_remediations(
    incident_id: UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: AuthenticatedUserData = Depends(
        require_roles("viewer", "responder", "approver", "admin")
    ),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[RemediationActionOut]:
    repo = OpsRepository()
    incident = await repo.get_incident(db, incident_id)
    if incident is None:
        raise OpsDomainError(
            status_code=404,
            code="INCIDENT_NOT_FOUND",
            message=f"Incident {incident_id} not found.",
        )

    all_actions = await repo.list_remediation_actions(db, incident_id)
    page = all_actions[offset : offset + limit]
    approvals_map = await repo.list_approvals_for_actions(db, [a.id for a in page])
    services = {s.id: s.name for s in await repo.list_services(db)}

    emails_by_uid: dict[UUID, str] = {}
    for approvals in approvals_map.values():
        for app in approvals:
            if app.decided_by_user_id not in emails_by_uid:
                u = await repo.get_user_by_id(db, app.decided_by_user_id)
                if u is not None:
                    emails_by_uid[u.id] = u.email

    items = [
        _to_action_out(
            a,
            service_name=services.get(a.target_service_id),
            approvals=approvals_map.get(a.id, []),
            emails_by_uid=emails_by_uid,
        )
        for a in page
    ]
    return PaginatedResponse(
        items=items, total=len(all_actions), limit=limit, offset=offset
    )


@router.post("/remediations/{action_id}/approve", response_model=HumanApprovalOut)
async def approve_remediation(
    action_id: UUID,
    req: ApproveRemediationRequest,
    request: Request,
    user: AuthenticatedUserData = Depends(require_roles("approver", "admin")),
    db: AsyncSession = Depends(get_db),
) -> HumanApprovalOut:
    service = ApprovalService()
    approval, _ = await service.approve(
        db,
        action_id=action_id,
        req=req,
        user=user,
        sse_broker=get_sse_broker(),
        audit_logger=get_audit_logger(),
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    return HumanApprovalOut(
        id=approval.id,
        remediation_action_id=approval.remediation_action_id,
        action_version=approval.action_version,
        action_parameters_sha256=approval.action_parameters_sha256,
        decision=str(approval.decision),  # type: ignore[arg-type]
        decided_by_user_id=approval.decided_by_user_id,
        decided_by_email=user.email,
        rationale=approval.rationale,
        expires_at=approval.expires_at,
        decided_at=approval.decided_at,
    )


@router.post("/remediations/{action_id}/reject")
async def reject_remediation(
    action_id: UUID,
    req: RejectRemediationRequest,
    request: Request,
    user: AuthenticatedUserData = Depends(require_roles("approver", "admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    service = ApprovalService()
    approval, action, run_id = await service.reject(
        db,
        action_id=action_id,
        req=req,
        user=user,
        sse_broker=get_sse_broker(),
        audit_logger=get_audit_logger(),
        investigation_trigger=get_investigation_trigger(),
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    return {
        "approval": HumanApprovalOut(
            id=approval.id,
            remediation_action_id=approval.remediation_action_id,
            action_version=approval.action_version,
            action_parameters_sha256=approval.action_parameters_sha256,
            decision=str(approval.decision),  # type: ignore[arg-type]
            decided_by_user_id=approval.decided_by_user_id,
            decided_by_email=user.email,
            rationale=approval.rationale,
            expires_at=approval.expires_at,
            decided_at=approval.decided_at,
        ),
        "action_status": str(action.status),
        "reinvestigation_run_id": str(run_id),
    }


@router.post(
    "/remediations/{action_id}/execute", response_model=ExecuteRemediationResponse
)
async def execute_remediation(
    action_id: UUID,
    request: Request,
    idempotency_key_header: str | None = Header(default=None, alias="Idempotency-Key"),
    req: ExecuteRemediationRequest | None = Body(default=None),
    user: AuthenticatedUserData = Depends(require_roles("approver", "admin")),
    db: AsyncSession = Depends(get_db),
) -> ExecuteRemediationResponse:
    idem_key = idempotency_key_header or (req.idempotency_key if req else None)
    if not idem_key or not idem_key.strip():
        raise OpsDomainError(
            status_code=422,
            code="MISSING_IDEMPOTENCY_KEY",
            message="Idempotency-Key header or body idempotency_key is required.",
        )

    executor = SandboxExecutor()
    execution, verification, incident, _ = await executor.execute(
        db,
        action_id=action_id,
        idempotency_key=idem_key.strip(),
        user=user,
        sse_broker=get_sse_broker(),
        audit_logger=get_audit_logger(),
        investigation_trigger=get_investigation_trigger(),
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()

    return ExecuteRemediationResponse(
        execution=ExecutionRunOut.model_validate(execution),
        verification=RecoveryVerificationOut.model_validate(verification),
        incident_status=str(incident.status),
    )


@router.get(
    "/incidents/{incident_id}/executions",
    response_model=PaginatedResponse[ExecutionRunOut],
)
async def list_executions(
    incident_id: UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: AuthenticatedUserData = Depends(
        require_roles("viewer", "responder", "approver", "admin")
    ),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ExecutionRunOut]:
    repo = OpsRepository()
    all_rows = await repo.list_executions(db, incident_id)
    page = all_rows[offset : offset + limit]
    return PaginatedResponse(
        items=[ExecutionRunOut.model_validate(r) for r in page],
        total=len(all_rows),
        limit=limit,
        offset=offset,
    )


@router.get(
    "/incidents/{incident_id}/verifications",
    response_model=PaginatedResponse[RecoveryVerificationOut],
)
async def list_verifications(
    incident_id: UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: AuthenticatedUserData = Depends(
        require_roles("viewer", "responder", "approver", "admin")
    ),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[RecoveryVerificationOut]:
    repo = OpsRepository()
    all_rows = await repo.list_verifications(db, incident_id)
    page = all_rows[offset : offset + limit]
    return PaginatedResponse(
        items=[RecoveryVerificationOut.model_validate(r) for r in page],
        total=len(all_rows),
        limit=limit,
        offset=offset,
    )
