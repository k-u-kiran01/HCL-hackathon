from __future__ import annotations

from uuid import UUID, uuid4

from app.core.interfaces import (
    AuditLoggerProtocol,
    LLMProviderProtocol,
    SSEBrokerProtocol,
)
from app.db.models import StakeholderUpdate
from app.ops.auth.auth_provider import AuthenticatedUserData
from app.ops.comms.communication_agent import CommunicationAgent
from app.ops.exceptions import OpsDomainError
from app.repositories.ops_repo import OpsRepository
from app.schemas.ops import GenerateCommRequest
from sqlalchemy.ext.asyncio import AsyncSession


class CommsService:
    """Generates and persists stakeholder updates across channels."""

    def __init__(
        self,
        *,
        llm_provider: LLMProviderProtocol | None = None,
        repo: OpsRepository | None = None,
    ) -> None:
        self._repo = repo or OpsRepository()
        self._agent = CommunicationAgent(llm_provider=llm_provider)

    async def generate_update(
        self,
        db: AsyncSession,
        *,
        incident_id: UUID,
        req: GenerateCommRequest,
        user: AuthenticatedUserData,
        sse_broker: SSEBrokerProtocol,
        audit_logger: AuditLoggerProtocol,
        ip_address: str | None = None,
    ) -> StakeholderUpdate:
        incident = await self._repo.get_incident(db, incident_id)
        if incident is None:
            raise OpsDomainError(
                status_code=404,
                code="INCIDENT_NOT_FOUND",
                message=f"Incident {incident_id} not found.",
            )

        primary_service_name = "unknown-service"
        if incident.primary_service_id is not None:
            svc = await self._repo.get_service_by_id(db, incident.primary_service_id)
            if svc is not None:
                primary_service_name = svc.name

        top_hypothesis = await self._repo.get_top_hypothesis(db, incident_id)
        remediations = await self._repo.list_remediation_actions(db, incident_id)
        verifications = await self._repo.list_verifications(db, incident_id)

        draft = await self._agent.draft_update(
            incident=incident,
            primary_service_name=primary_service_name,
            top_hypothesis=top_hypothesis,
            latest_remediation=remediations[0] if remediations else None,
            latest_verification=verifications[0] if verifications else None,
            audience=req.audience,
            channel=req.channel,
        )

        update = StakeholderUpdate(
            id=uuid4(),
            incident_id=incident.id,
            audience=req.audience,
            channel=req.channel,
            title=draft.title[:300],
            body_markdown=draft.body_markdown,
            incident_status_at_time=incident.status,
            generated_by="communication_agent",
        )
        saved = await self._repo.create_stakeholder_update(db, update)

        await sse_broker.publish(
            incident.id,
            "communication.generated",
            {
                "update_id": str(saved.id),
                "audience": req.audience,
                "channel": req.channel,
                "title": saved.title,
            },
            actor=user.email,
        )

        await audit_logger.log(
            db,
            actor_type="user",
            actor_id=str(user.id),
            action="communication.generated",
            resource_type="stakeholder_update",
            resource_id=str(saved.id),
            incident_id=incident.id,
            details={
                "audience": req.audience,
                "channel": req.channel,
                "title": saved.title,
            },
            ip_address=ip_address,
        )

        return saved
