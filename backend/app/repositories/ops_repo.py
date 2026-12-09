from __future__ import annotations

from uuid import UUID

from app.db.models import (
    AuditLog,
    EvaluationRun,
    Evidence,
    ExecutionRun,
    HumanApproval,
    Incident,
    IncidentEvent,
    InvestigationRun,
    KnowledgeArticle,
    NormalizedEvent,
    RecoveryVerification,
    RemediationAction,
    RootCauseHypothesis,
    Service,
    StakeholderUpdate,
    User,
)
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession


class OpsRepository:
    """Data-access layer for Agent 3 operational, governance, knowledge, and evaluation records."""

    async def get_user_by_email(self, db: AsyncSession, email: str) -> User | None:
        stmt = select(User).where(User.email == email)
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_user_by_id(self, db: AsyncSession, user_id: UUID) -> User | None:
        stmt = select(User).where(User.id == user_id)
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_incident(
        self, db: AsyncSession, incident_id: UUID
    ) -> Incident | None:
        stmt = select(Incident).where(Incident.id == incident_id)
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_service_by_id(
        self, db: AsyncSession, service_id: UUID
    ) -> Service | None:
        stmt = select(Service).where(Service.id == service_id)
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_service_by_name(self, db: AsyncSession, name: str) -> Service | None:
        stmt = select(Service).where(Service.name == name)
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def list_services(self, db: AsyncSession) -> list[Service]:
        stmt = select(Service).order_by(Service.name.asc())
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def get_latest_investigation_run(
        self, db: AsyncSession, incident_id: UUID
    ) -> InvestigationRun | None:
        stmt = (
            select(InvestigationRun)
            .where(InvestigationRun.incident_id == incident_id)
            .order_by(InvestigationRun.run_number.desc())
            .limit(1)
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_hypothesis(
        self, db: AsyncSession, hypothesis_id: UUID
    ) -> RootCauseHypothesis | None:
        stmt = select(RootCauseHypothesis).where(
            RootCauseHypothesis.id == hypothesis_id
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_top_hypothesis(
        self,
        db: AsyncSession,
        incident_id: UUID,
        investigation_run_id: UUID | None = None,
    ) -> RootCauseHypothesis | None:
        stmt = select(RootCauseHypothesis).where(
            RootCauseHypothesis.incident_id == incident_id
        )
        if investigation_run_id is not None:
            stmt = stmt.where(
                RootCauseHypothesis.investigation_run_id == investigation_run_id
            )
        stmt = stmt.order_by(
            RootCauseHypothesis.created_at.desc(), RootCauseHypothesis.rank.asc()
        ).limit(1)
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def list_hypotheses_for_incident(
        self, db: AsyncSession, incident_id: UUID
    ) -> list[RootCauseHypothesis]:
        stmt = (
            select(RootCauseHypothesis)
            .where(RootCauseHypothesis.incident_id == incident_id)
            .order_by(
                RootCauseHypothesis.created_at.desc(), RootCauseHypothesis.rank.asc()
            )
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def list_evidence_for_incident(
        self,
        db: AsyncSession,
        incident_id: UUID,
        investigation_run_id: UUID | None = None,
    ) -> list[Evidence]:
        stmt = select(Evidence).where(Evidence.incident_id == incident_id)
        if investigation_run_id is not None:
            stmt = stmt.where(Evidence.investigation_run_id == investigation_run_id)
        stmt = stmt.order_by(Evidence.relevance_score.desc(), Evidence.created_at.asc())
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def list_events_for_incident(
        self, db: AsyncSession, incident_id: UUID
    ) -> list[NormalizedEvent]:
        stmt = (
            select(NormalizedEvent)
            .join(IncidentEvent, IncidentEvent.event_id == NormalizedEvent.id)
            .where(IncidentEvent.incident_id == incident_id)
            .order_by(NormalizedEvent.occurred_at.asc())
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def create_remediation_action(
        self, db: AsyncSession, action: RemediationAction
    ) -> RemediationAction:
        db.add(action)
        await db.flush()
        await db.refresh(action)
        return action

    async def get_remediation_action(
        self, db: AsyncSession, action_id: UUID
    ) -> RemediationAction | None:
        stmt = select(RemediationAction).where(RemediationAction.id == action_id)
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def list_remediation_actions(
        self, db: AsyncSession, incident_id: UUID
    ) -> list[RemediationAction]:
        stmt = (
            select(RemediationAction)
            .where(RemediationAction.incident_id == incident_id)
            .order_by(RemediationAction.created_at.desc())
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def create_approval(
        self, db: AsyncSession, approval: HumanApproval
    ) -> HumanApproval:
        db.add(approval)
        await db.flush()
        await db.refresh(approval)
        return approval

    async def get_latest_approval(
        self, db: AsyncSession, remediation_action_id: UUID
    ) -> HumanApproval | None:
        stmt = (
            select(HumanApproval)
            .where(HumanApproval.remediation_action_id == remediation_action_id)
            .order_by(HumanApproval.decided_at.desc())
            .limit(1)
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def list_approvals_for_actions(
        self, db: AsyncSession, action_ids: list[UUID]
    ) -> dict[UUID, list[HumanApproval]]:
        if not action_ids:
            return {}
        stmt = (
            select(HumanApproval)
            .where(HumanApproval.remediation_action_id.in_(action_ids))
            .order_by(HumanApproval.decided_at.desc())
        )
        result = await db.execute(stmt)
        grouped: dict[UUID, list[HumanApproval]] = {aid: [] for aid in action_ids}
        for row in result.scalars().all():
            grouped.setdefault(row.remediation_action_id, []).append(row)
        return grouped

    async def get_execution_by_idempotency_key(
        self, db: AsyncSession, idempotency_key: str
    ) -> ExecutionRun | None:
        stmt = select(ExecutionRun).where(
            ExecutionRun.idempotency_key == idempotency_key
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def create_execution_run(
        self, db: AsyncSession, execution: ExecutionRun
    ) -> ExecutionRun:
        db.add(execution)
        await db.flush()
        await db.refresh(execution)
        return execution

    async def list_executions(
        self, db: AsyncSession, incident_id: UUID
    ) -> list[ExecutionRun]:
        stmt = (
            select(ExecutionRun)
            .where(ExecutionRun.incident_id == incident_id)
            .order_by(ExecutionRun.created_at.desc())
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def create_recovery_verification(
        self, db: AsyncSession, verification: RecoveryVerification
    ) -> RecoveryVerification:
        db.add(verification)
        await db.flush()
        await db.refresh(verification)
        return verification

    async def list_verifications(
        self, db: AsyncSession, incident_id: UUID
    ) -> list[RecoveryVerification]:
        stmt = (
            select(RecoveryVerification)
            .where(RecoveryVerification.incident_id == incident_id)
            .order_by(RecoveryVerification.verified_at.desc())
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def get_verification_for_execution(
        self, db: AsyncSession, execution_run_id: UUID
    ) -> RecoveryVerification | None:
        stmt = (
            select(RecoveryVerification)
            .where(RecoveryVerification.execution_run_id == execution_run_id)
            .order_by(RecoveryVerification.verified_at.desc())
            .limit(1)
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def create_stakeholder_update(
        self, db: AsyncSession, update: StakeholderUpdate
    ) -> StakeholderUpdate:
        db.add(update)
        await db.flush()
        await db.refresh(update)
        return update

    async def list_stakeholder_updates(
        self, db: AsyncSession, incident_id: UUID
    ) -> list[StakeholderUpdate]:
        stmt = (
            select(StakeholderUpdate)
            .where(StakeholderUpdate.incident_id == incident_id)
            .order_by(StakeholderUpdate.created_at.desc())
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def create_knowledge_article(
        self, db: AsyncSession, article: KnowledgeArticle
    ) -> KnowledgeArticle:
        db.add(article)
        await db.flush()
        await db.refresh(article)
        return article

    async def get_knowledge_article(
        self, db: AsyncSession, article_id: UUID
    ) -> KnowledgeArticle | None:
        stmt = select(KnowledgeArticle).where(KnowledgeArticle.id == article_id)
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def list_knowledge_articles(
        self, db: AsyncSession, limit: int = 20, offset: int = 0
    ) -> tuple[list[KnowledgeArticle], int]:
        count_stmt = select(func.count()).select_from(KnowledgeArticle)
        total = int((await db.execute(count_stmt)).scalar_one())
        stmt = (
            select(KnowledgeArticle)
            .order_by(KnowledgeArticle.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await db.execute(stmt)
        return list(result.scalars().all()), total

    async def get_latest_audit_log_for_update(
        self, db: AsyncSession
    ) -> AuditLog | None:
        stmt = (
            select(AuditLog)
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .limit(1)
        )
        dialect_name = db.bind.dialect.name if db.bind is not None else ""
        if dialect_name == "postgresql":
            stmt = stmt.with_for_update()
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def create_audit_log(self, db: AsyncSession, entry: AuditLog) -> AuditLog:
        db.add(entry)
        await db.flush()
        await db.refresh(entry)
        return entry

    async def list_audit_logs(
        self,
        db: AsyncSession,
        *,
        incident_id: UUID | None = None,
        actor_type: str | None = None,
        action: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AuditLog], int]:
        filters = []
        if incident_id is not None:
            filters.append(AuditLog.incident_id == incident_id)
        if actor_type is not None:
            filters.append(AuditLog.actor_type == actor_type)
        if action is not None:
            filters.append(AuditLog.action == action)

        count_stmt = select(func.count()).select_from(AuditLog)
        stmt = select(AuditLog)
        for cond in filters:
            count_stmt = count_stmt.where(cond)
            stmt = stmt.where(cond)

        total = int((await db.execute(count_stmt)).scalar_one())
        stmt = (
            stmt.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await db.execute(stmt)
        return list(result.scalars().all()), total

    async def get_all_audit_logs_ordered(self, db: AsyncSession) -> list[AuditLog]:
        stmt = select(AuditLog).order_by(AuditLog.created_at.asc(), AuditLog.id.asc())
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def create_evaluation_run(
        self, db: AsyncSession, run: EvaluationRun
    ) -> EvaluationRun:
        db.add(run)
        await db.flush()
        await db.refresh(run)
        return run

    async def list_evaluation_runs(
        self,
        db: AsyncSession,
        *,
        scenario_id: str | None = None,
        mode: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[EvaluationRun], int]:
        filters = []
        if scenario_id is not None:
            filters.append(EvaluationRun.scenario_id == scenario_id)
        if mode is not None:
            filters.append(EvaluationRun.mode == mode)

        count_stmt = select(func.count()).select_from(EvaluationRun)
        stmt = select(EvaluationRun)
        for cond in filters:
            count_stmt = count_stmt.where(cond)
            stmt = stmt.where(cond)

        total = int((await db.execute(count_stmt)).scalar_one())
        stmt = (
            stmt.order_by(EvaluationRun.created_at.desc()).limit(limit).offset(offset)
        )
        result = await db.execute(stmt)
        return list(result.scalars().all()), total
