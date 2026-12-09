"""NormalizedEvent and IncidentEvent repository."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import IncidentEvent, NormalizedEvent
from app.repositories.base import BaseRepository


class EventRepository(BaseRepository[NormalizedEvent]):
    model = NormalizedEvent

    def __init__(self, db: AsyncSession) -> None:
        super().__init__(db)

    async def get_by_dedup_hash(self, dedup_hash: str) -> NormalizedEvent | None:
        return await self.db.scalar(
            select(NormalizedEvent).where(NormalizedEvent.dedup_hash == dedup_hash)
        )

    async def get_latest_incident_link_for_event(
        self, event_id: UUID
    ) -> IncidentEvent | None:
        return await self.db.scalar(
            select(IncidentEvent)
            .where(IncidentEvent.event_id == event_id)
            .order_by(IncidentEvent.linked_at.desc())
        )

    async def list_unattached_since(self, since: datetime) -> list[NormalizedEvent]:
        attached_subq = select(IncidentEvent.event_id)
        stmt = (
            select(NormalizedEvent)
            .where(
                NormalizedEvent.occurred_at >= since,
                ~NormalizedEvent.id.in_(attached_subq),
            )
            .order_by(NormalizedEvent.occurred_at.asc())
        )
        return list((await self.db.scalars(stmt)).all())

    async def list_for_incident(
        self, incident_id: UUID, *, limit: int = 100, offset: int = 0
    ) -> tuple[list[tuple[IncidentEvent, NormalizedEvent]], int]:
        total = int(
            await self.db.scalar(
                select(func.count())
                .select_from(IncidentEvent)
                .where(IncidentEvent.incident_id == incident_id)
            )
            or 0
        )
        stmt = (
            select(IncidentEvent, NormalizedEvent)
            .join(NormalizedEvent, IncidentEvent.event_id == NormalizedEvent.id)
            .where(IncidentEvent.incident_id == incident_id)
            .order_by(NormalizedEvent.occurred_at.asc(), IncidentEvent.linked_at.asc())
            .limit(limit)
            .offset(offset)
        )
        rows = (await self.db.execute(stmt)).all()
        return [(row[0], row[1]) for row in rows], total
