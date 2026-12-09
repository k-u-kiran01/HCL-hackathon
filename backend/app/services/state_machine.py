"""Canonical Incident State Machine with optimistic locking and audit/SSE hooks."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import InvalidStateTransitionError, OptimisticLockError
from app.core.interfaces import AuditLoggerProtocol, SSEBrokerProtocol
from app.core.metrics import INCIDENT_TRANSITIONS_TOTAL
from app.db.models import Incident, IncidentStatus

ALLOWED_TRANSITIONS: dict[IncidentStatus, set[IncidentStatus]] = {
    IncidentStatus.DETECTED: {
        IncidentStatus.CORRELATING,
        IncidentStatus.INVESTIGATING,
    },
    IncidentStatus.CORRELATING: {
        IncidentStatus.INVESTIGATING,
    },
    IncidentStatus.INVESTIGATING: {
        IncidentStatus.RCA_READY,
        IncidentStatus.INVESTIGATING,
    },
    IncidentStatus.RCA_READY: {
        IncidentStatus.REMEDIATION_PROPOSED,
        IncidentStatus.INVESTIGATING,
    },
    IncidentStatus.REMEDIATION_PROPOSED: {
        IncidentStatus.PENDING_APPROVAL,
        IncidentStatus.INVESTIGATING,
    },
    IncidentStatus.PENDING_APPROVAL: {
        IncidentStatus.APPROVED,
        IncidentStatus.INVESTIGATING,
    },
    IncidentStatus.APPROVED: {
        IncidentStatus.EXECUTING,
        IncidentStatus.INVESTIGATING,
    },
    IncidentStatus.EXECUTING: {
        IncidentStatus.VERIFYING_RECOVERY,
        IncidentStatus.INVESTIGATING,
    },
    IncidentStatus.VERIFYING_RECOVERY: {
        IncidentStatus.RESOLVED,
        IncidentStatus.INVESTIGATING,
    },
    IncidentStatus.RESOLVED: {
        IncidentStatus.CLOSED,
    },
    IncidentStatus.CLOSED: set(),
}


class IncidentStateMachine:
    """Enforces canonical incident lifecycle transitions and optimistic concurrency."""

    @staticmethod
    def validate_transition(current_status: IncidentStatus, target_status: IncidentStatus) -> None:
        if current_status == IncidentStatus.CLOSED:
            raise InvalidStateTransitionError(
                "Closed incidents are terminal and cannot transition to any other status.",
                details={
                    "current_status": current_status.value,
                    "requested_status": target_status.value,
                },
            )
        allowed = ALLOWED_TRANSITIONS.get(current_status, set())
        if target_status not in allowed:
            raise InvalidStateTransitionError(
                f"Cannot transition incident from '{current_status.value}' to '{target_status.value}'.",
                details={
                    "current_status": current_status.value,
                    "requested_status": target_status.value,
                    "allowed_targets": sorted(item.value for item in allowed),
                },
            )

    @classmethod
    async def transition(
        cls,
        db: AsyncSession,
        incident: Incident,
        target_status: IncidentStatus,
        *,
        actor: str = "system",
        actor_type: str = "system",
        expected_version: int | None = None,
        sse_broker: SSEBrokerProtocol | None = None,
        audit_logger: AuditLoggerProtocol | None = None,
        knowledge_article_id: UUID | None = None,
    ) -> Incident:
        previous_status = incident.status
        cls.validate_transition(previous_status, target_status)

        check_version = expected_version if expected_version is not None else incident.version
        now = datetime.now(timezone.utc)
        update_values: dict[str, object] = {
            "status": target_status,
            "version": check_version + 1,
            "updated_at": now,
        }

        if target_status == IncidentStatus.RESOLVED and incident.resolved_at is None:
            detected_at = incident.detected_at
            if detected_at.tzinfo is None:
                detected_at = detected_at.replace(tzinfo=timezone.utc)
            mttr = max(0, int((now - detected_at).total_seconds()))
            update_values["resolved_at"] = now
            update_values["mttr_seconds"] = mttr

        stmt = (
            update(Incident)
            .where(Incident.id == incident.id, Incident.version == check_version)
            .values(**update_values)
        )
        result = await db.execute(stmt)
        if result.rowcount != 1:
            raise OptimisticLockError(
                f"Concurrent modification detected for incident {incident.incident_key}",
                details={"incident_id": str(incident.id), "expected_version": check_version},
            )

        await db.flush()
        await db.refresh(incident)

        INCIDENT_TRANSITIONS_TOTAL.labels(
            from_status=previous_status.value,
            to_status=target_status.value,
        ).inc()

        if audit_logger is not None:
            await audit_logger.log(
                db,
                actor_type=actor_type,
                actor_id=actor,
                action="incident.status_transition",
                resource_type="incident",
                resource_id=str(incident.id),
                incident_id=incident.id,
                details={
                    "previous_status": previous_status.value,
                    "status": target_status.value,
                    "version": incident.version,
                },
            )

        if sse_broker is not None:
            await sse_broker.publish(
                incident.id,
                "incident.updated",
                {
                    "incident_key": incident.incident_key,
                    "previous_status": previous_status.value,
                    "status": target_status.value,
                    "severity": incident.severity.value,
                    "version": incident.version,
                },
                actor=actor,
            )
            if target_status == IncidentStatus.RESOLVED:
                await sse_broker.publish(
                    incident.id,
                    "incident.resolved",
                    {
                        "incident_key": incident.incident_key,
                        "resolved_at": incident.resolved_at.isoformat() if incident.resolved_at else None,
                        "mttr_seconds": incident.mttr_seconds,
                        "knowledge_article_id": (
                            str(knowledge_article_id) if knowledge_article_id else None
                        ),
                    },
                    actor=actor,
                )

        return incident
