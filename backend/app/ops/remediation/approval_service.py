from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from app.core.config import settings
from app.core.interfaces import (
    AuditLoggerProtocol,
    InvestigationTriggerProtocol,
    SSEBrokerProtocol,
)
from app.db.models import HumanApproval, RemediationAction
from app.ops.auth.auth_provider import AuthenticatedUserData
from app.ops.exceptions import OpsDomainError
from app.ops.remediation.catalog import compute_parameters_sha256
from app.repositories.ops_repo import OpsRepository
from app.schemas.remediation import ApproveRemediationRequest, RejectRemediationRequest
from app.services.state_machine import IncidentStateMachine
from sqlalchemy.ext.asyncio import AsyncSession


class ApprovalService:
    """Enforces cryptographically bound Human-in-the-Loop approvals and rejections."""

    def __init__(self, repo: OpsRepository | None = None) -> None:
        self._repo = repo or OpsRepository()

    async def approve(
        self,
        db: AsyncSession,
        *,
        action_id: UUID,
        req: ApproveRemediationRequest,
        user: AuthenticatedUserData,
        sse_broker: SSEBrokerProtocol,
        audit_logger: AuditLoggerProtocol,
        ip_address: str | None = None,
    ) -> tuple[HumanApproval, RemediationAction]:
        action = await self._repo.get_remediation_action(db, action_id)
        if action is None:
            raise OpsDomainError(
                status_code=404,
                code="REMEDIATION_NOT_FOUND",
                message=f"Remediation action {action_id} not found.",
            )

        incident = await self._repo.get_incident(db, action.incident_id)
        if incident is None:
            raise OpsDomainError(
                status_code=404,
                code="INCIDENT_NOT_FOUND",
                message=f"Incident {action.incident_id} not found.",
            )

        if str(action.status) not in ("proposed", "pending_approval"):
            raise OpsDomainError(
                status_code=409,
                code="INVALID_REMEDIATION_STATE",
                message=f"Cannot approve remediation action in status '{action.status}'.",
                details={"current_status": str(action.status)},
            )

        if str(action.policy_validation_status) != "passed":
            raise OpsDomainError(
                status_code=422,
                code="POLICY_VIOLATION",
                message="Cannot approve a remediation action that failed policy validation.",
                details={"policy_violations": action.policy_violations_json},
            )

        canonical_sha = compute_parameters_sha256(action.parameters_json)
        if (
            action.version != req.action_version
            or action.parameters_sha256 != req.action_parameters_sha256
            or canonical_sha != req.action_parameters_sha256
        ):
            raise OpsDomainError(
                status_code=409,
                code="STALE_APPROVAL_MISMATCH",
                message=(
                    "Approval request version or parameters_sha256 does not match the "
                    "current remediation action specification."
                ),
                details={
                    "expected_version": action.version,
                    "received_version": req.action_version,
                    "expected_parameters_sha256": action.parameters_sha256,
                    "received_parameters_sha256": req.action_parameters_sha256,
                },
            )

        now = datetime.now(timezone.utc)
        ttl_minutes = int(getattr(settings, "APPROVAL_TTL_MINUTES", 30))
        approval = HumanApproval(
            id=uuid4(),
            incident_id=incident.id,
            remediation_action_id=action.id,
            action_version=action.version,
            action_parameters_sha256=action.parameters_sha256,
            decision="approved",
            decided_by_user_id=user.id,
            rationale=req.rationale,
            expires_at=now + timedelta(minutes=ttl_minutes),
            decided_at=now,
        )
        saved_approval = await self._repo.create_approval(db, approval)

        action.status = "approved"
        action.updated_at = now
        await db.flush()

        await IncidentStateMachine.transition(
            db,
            incident,
            "approved",
            actor=user.email,
            sse_broker=sse_broker,
            audit_logger=audit_logger,
        )

        await sse_broker.publish(
            incident.id,
            "approval.decided",
            {
                "remediation_action_id": str(action.id),
                "approval_id": str(saved_approval.id),
                "decision": "approved",
                "decided_by": user.email,
                "rationale": req.rationale,
            },
            actor=user.email,
        )

        await audit_logger.log(
            db,
            actor_type="user",
            actor_id=str(user.id),
            action="remediation.approved",
            resource_type="remediation_action",
            resource_id=str(action.id),
            incident_id=incident.id,
            details={
                "approval_id": str(saved_approval.id),
                "action_version": action.version,
                "parameters_sha256": action.parameters_sha256,
                "decided_by_email": user.email,
                "expires_at": saved_approval.expires_at.isoformat(),
            },
            ip_address=ip_address,
        )

        return saved_approval, action

    async def reject(
        self,
        db: AsyncSession,
        *,
        action_id: UUID,
        req: RejectRemediationRequest,
        user: AuthenticatedUserData,
        sse_broker: SSEBrokerProtocol,
        audit_logger: AuditLoggerProtocol,
        investigation_trigger: InvestigationTriggerProtocol,
        ip_address: str | None = None,
    ) -> tuple[HumanApproval, RemediationAction, UUID]:
        action = await self._repo.get_remediation_action(db, action_id)
        if action is None:
            raise OpsDomainError(
                status_code=404,
                code="REMEDIATION_NOT_FOUND",
                message=f"Remediation action {action_id} not found.",
            )

        incident = await self._repo.get_incident(db, action.incident_id)
        if incident is None:
            raise OpsDomainError(
                status_code=404,
                code="INCIDENT_NOT_FOUND",
                message=f"Incident {action.incident_id} not found.",
            )

        if str(action.status) not in ("proposed", "pending_approval"):
            raise OpsDomainError(
                status_code=409,
                code="INVALID_REMEDIATION_STATE",
                message=f"Cannot reject remediation action in status '{action.status}'.",
                details={"current_status": str(action.status)},
            )

        now = datetime.now(timezone.utc)
        approval = HumanApproval(
            id=uuid4(),
            incident_id=incident.id,
            remediation_action_id=action.id,
            action_version=action.version,
            action_parameters_sha256=action.parameters_sha256,
            decision="rejected",
            decided_by_user_id=user.id,
            rationale=req.rationale,
            expires_at=now,
            decided_at=now,
        )
        saved_approval = await self._repo.create_approval(db, approval)

        action.status = "rejected"
        action.updated_at = now
        await db.flush()

        await IncidentStateMachine.transition(
            db,
            incident,
            "investigating",
            actor=user.email,
            sse_broker=sse_broker,
            audit_logger=audit_logger,
        )

        await sse_broker.publish(
            incident.id,
            "approval.decided",
            {
                "remediation_action_id": str(action.id),
                "approval_id": str(saved_approval.id),
                "decision": "rejected",
                "decided_by": user.email,
                "rationale": req.rationale,
            },
            actor=user.email,
        )

        await audit_logger.log(
            db,
            actor_type="user",
            actor_id=str(user.id),
            action="remediation.rejected",
            resource_type="remediation_action",
            resource_id=str(action.id),
            incident_id=incident.id,
            details={
                "approval_id": str(saved_approval.id),
                "rationale": req.rationale,
                "target_agents": req.target_agents or [],
                "decided_by_email": user.email,
            },
            ip_address=ip_address,
        )

        run_id = await investigation_trigger.start_investigation(
            db,
            incident.id,
            trigger_reason="rejection_feedback",
            feedback_text=req.rationale,
            target_agents=req.target_agents,
        )

        return saved_approval, action, run_id
