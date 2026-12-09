"""Incident repository with filtering, summary counts, and correlation queries."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    Evidence,
    Incident,
    IncidentEvent,
    IncidentStatus,
    InvestigationRun,
    NormalizedEvent,
    RemediationAction,
    RootCauseHypothesis,
    SeverityLevel,
    StakeholderUpdate,
)
from app.repositories.base import BaseRepository


class IncidentRepository(BaseRepository[Incident]):
    model = Incident

    def __init__(self, db: AsyncSession) -> None:
        super().__init__(db)

    async def get_by_key(self, incident_key: str) -> Incident | None:
        return await self.db.scalar(
            select(Incident).where(Incident.incident_key == incident_key)
        )

    async def list_incidents(
        self,
        *,
        status: IncidentStatus | None = None,
        severity: SeverityLevel | None = None,
        service_id: UUID | None = None,
        search: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Incident], int]:
        filters = []
        if status is not None:
            filters.append(Incident.status == status)
        if severity is not None:
            filters.append(Incident.severity == severity)
        if service_id is not None:
            filters.append(Incident.primary_service_id == service_id)
        if search:
            pattern = f"%{search.strip()}%"
            filters.append(
                or_(
                    Incident.incident_key.ilike(pattern),
                    Incident.title.ilike(pattern),
                    Incident.summary.ilike(pattern),
                    Incident.correlation_key.ilike(pattern),
                )
            )

        count_stmt = select(func.count()).select_from(Incident)
        list_stmt = select(Incident).order_by(Incident.detected_at.desc(), Incident.created_at.desc())
        if filters:
            count_stmt = count_stmt.where(*filters)
            list_stmt = list_stmt.where(*filters)

        total = int(await self.db.scalar(count_stmt) or 0)
        items = list((await self.db.scalars(list_stmt.limit(limit).offset(offset))).all())
        return items, total

    async def list_active_since(self, since: datetime) -> list[Incident]:
        stmt = (
            select(Incident)
            .where(
                Incident.status.notin_([IncidentStatus.RESOLVED, IncidentStatus.CLOSED]),
                Incident.detected_at >= since,
            )
            .order_by(Incident.detected_at.desc())
        )
        return list((await self.db.scalars(stmt)).all())

    async def get_events_for_incidents(
        self, incident_ids: list[UUID]
    ) -> dict[UUID, list[NormalizedEvent]]:
        if not incident_ids:
            return {}
        stmt = (
            select(IncidentEvent.incident_id, NormalizedEvent)
            .join(NormalizedEvent, IncidentEvent.event_id == NormalizedEvent.id)
            .where(IncidentEvent.incident_id.in_(incident_ids))
        )
        rows = (await self.db.execute(stmt)).all()
        grouped: dict[UUID, list[NormalizedEvent]] = {inc_id: [] for inc_id in incident_ids}
        for inc_id, ev in rows:
            grouped.setdefault(inc_id, []).append(ev)
        return grouped

    async def next_incident_key(self, year: int) -> str:
        prefix = f"INC-{year}-"
        stmt = select(Incident.incident_key).where(Incident.incident_key.like(f"{prefix}%"))
        keys = list((await self.db.scalars(stmt)).all())
        max_seq = 0
        for key in keys:
            tail = key[len(prefix) :]
            if tail.isdigit():
                max_seq = max(max_seq, int(tail))
        return f"{prefix}{max_seq + 1:04d}"

    async def link_event(
        self,
        incident_id: UUID,
        event_id: UUID,
        *,
        correlation_reason: str,
        correlation_score: float,
    ) -> IncidentEvent:
        existing = await self.db.scalar(
            select(IncidentEvent).where(
                IncidentEvent.incident_id == incident_id,
                IncidentEvent.event_id == event_id,
            )
        )
        if existing is not None:
            return existing
        link = IncidentEvent(
            incident_id=incident_id,
            event_id=event_id,
            correlation_reason=correlation_reason,
            correlation_score=round(float(correlation_score), 3),
        )
        self.db.add(link)
        await self.db.flush()
        return link

    async def get_summary_counts(self, incident_id: UUID) -> dict[str, int]:
        events_count = int(
            await self.db.scalar(
                select(func.count())
                .select_from(IncidentEvent)
                .where(IncidentEvent.incident_id == incident_id)
            )
            or 0
        )
        investigations_count = int(
            await self.db.scalar(
                select(func.count())
                .select_from(InvestigationRun)
                .where(InvestigationRun.incident_id == incident_id)
            )
            or 0
        )
        evidence_count = int(
            await self.db.scalar(
                select(func.count())
                .select_from(Evidence)
                .where(Evidence.incident_id == incident_id)
            )
            or 0
        )
        hypotheses_count = int(
            await self.db.scalar(
                select(func.count())
                .select_from(RootCauseHypothesis)
                .where(RootCauseHypothesis.incident_id == incident_id)
            )
            or 0
        )
        remediations_count = int(
            await self.db.scalar(
                select(func.count())
                .select_from(RemediationAction)
                .where(RemediationAction.incident_id == incident_id)
            )
            or 0
        )
        communications_count = int(
            await self.db.scalar(
                select(func.count())
                .select_from(StakeholderUpdate)
                .where(StakeholderUpdate.incident_id == incident_id)
            )
            or 0
        )
        return {
            "events_count": events_count,
            "investigations_count": investigations_count,
            "evidence_count": evidence_count,
            "hypotheses_count": hypotheses_count,
            "remediations_count": remediations_count,
            "communications_count": communications_count,
        }
