"""Incidents REST router (list, detail, update/close, correlated events timeline)."""

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import NotFoundError, OptimisticLockError
from app.core.registry import RESPONDER_ROLES, VIEWER_ROLES, registry, require_roles
from app.db.models import Incident, IncidentStatus, SeverityLevel
from app.repositories.event_repo import EventRepository
from app.repositories.incident_repo import IncidentRepository
from app.repositories.service_repo import ServiceRepository
from app.schemas.common import PaginatedResponse
from app.schemas.event import NormalizedEventRead
from app.schemas.incident import (
    IncidentDetailRead,
    IncidentRead,
    IncidentSummaryCounts,
    IncidentUpdateRequest,
)
from app.services.state_machine import IncidentStateMachine

router = APIRouter(prefix="/api/v1/incidents", tags=["incidents"])


async def _to_incident_read(
    incident: Incident, service_repo: ServiceRepository
) -> IncidentRead:
    svc_name: str | None = None
    if incident.primary_service_id is not None:
        svc = await service_repo.get(incident.primary_service_id)
        svc_name = svc.name if svc is not None else None
    data = IncidentRead.model_validate(incident)
    data.primary_service_name = svc_name
    return data


@router.get("", response_model=PaginatedResponse[IncidentRead])
async def list_incidents(
    status: IncidentStatus | None = Query(default=None),
    severity: SeverityLevel | None = Query(default=None),
    service_id: UUID | None = Query(default=None),
    search: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    _=Depends(require_roles(*VIEWER_ROLES)),
) -> PaginatedResponse[IncidentRead]:
    inc_repo = IncidentRepository(db)
    svc_repo = ServiceRepository(db)
    items, total = await inc_repo.list_incidents(
        status=status,
        severity=severity,
        service_id=service_id,
        search=search,
        limit=limit,
        offset=offset,
    )
    all_services = await svc_repo.list_all_services()
    svc_names = {s.id: s.name for s in all_services}

    read_items: list[IncidentRead] = []
    for inc in items:
        item = IncidentRead.model_validate(inc)
        item.primary_service_name = (
            svc_names.get(inc.primary_service_id) if inc.primary_service_id else None
        )
        read_items.append(item)

    return PaginatedResponse[IncidentRead](
        items=read_items,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{incident_id}", response_model=IncidentDetailRead)
async def get_incident(
    incident_id: UUID,
    db: AsyncSession = Depends(get_db),
    _=Depends(require_roles(*VIEWER_ROLES)),
) -> IncidentDetailRead:
    inc_repo = IncidentRepository(db)
    svc_repo = ServiceRepository(db)
    incident = await inc_repo.get(incident_id)
    if incident is None:
        raise NotFoundError(f"Incident {incident_id} not found")

    counts = await inc_repo.get_summary_counts(incident_id)
    base = await _to_incident_read(incident, svc_repo)
    return IncidentDetailRead(
        **base.model_dump(),
        summary_counts=IncidentSummaryCounts(**counts),
    )


@router.patch("/{incident_id}", response_model=IncidentRead)
async def update_incident(
    incident_id: UUID,
    payload: IncidentUpdateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(require_roles(*RESPONDER_ROLES)),
) -> IncidentRead:
    inc_repo = IncidentRepository(db)
    svc_repo = ServiceRepository(db)
    incident = await inc_repo.get(incident_id)
    if incident is None:
        raise NotFoundError(f"Incident {incident_id} not found")

    if payload.expected_version is not None and payload.expected_version != incident.version:
        raise OptimisticLockError(
            f"Version mismatch for incident {incident.incident_key}",
            details={
                "expected_version": payload.expected_version,
                "current_version": incident.version,
            },
        )

    actor_id = str(getattr(user, "email", getattr(user, "id", "responder")))
    previous_status = incident.status
    fields_changed = False

    if payload.title is not None and payload.title != incident.title:
        incident.title = payload.title
        fields_changed = True
    if payload.summary is not None and payload.summary != incident.summary:
        incident.summary = payload.summary
        fields_changed = True
    if payload.severity is not None and payload.severity != incident.severity:
        incident.severity = payload.severity
        fields_changed = True

    if payload.status is not None and payload.status != incident.status:
        await IncidentStateMachine.transition(
            db,
            incident,
            payload.status,
            actor=actor_id,
            actor_type="user",
            expected_version=incident.version,
            sse_broker=registry.sse_broker,
            audit_logger=registry.audit_logger,
        )
    elif fields_changed:
        incident.version += 1
        incident.updated_at = datetime.now(timezone.utc)
        await db.flush()
        await registry.audit_logger.log(
            db,
            actor_type="user",
            actor_id=actor_id,
            action="incident.updated",
            resource_type="incident",
            resource_id=str(incident.id),
            incident_id=incident.id,
            details={"severity": incident.severity.value, "version": incident.version},
        )
        await registry.sse_broker.publish(
            incident.id,
            "incident.updated",
            {
                "incident_key": incident.incident_key,
                "previous_status": previous_status.value,
                "status": incident.status.value,
                "severity": incident.severity.value,
                "version": incident.version,
            },
            actor=actor_id,
        )

    await db.commit()
    await db.refresh(incident)
    return await _to_incident_read(incident, svc_repo)


@router.get("/{incident_id}/events", response_model=PaginatedResponse[NormalizedEventRead])
async def list_incident_events(
    incident_id: UUID,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    _=Depends(require_roles(*VIEWER_ROLES)),
) -> PaginatedResponse[NormalizedEventRead]:
    inc_repo = IncidentRepository(db)
    incident = await inc_repo.get(incident_id)
    if incident is None:
        raise NotFoundError(f"Incident {incident_id} not found")

    event_repo = EventRepository(db)
    rows, total = await event_repo.list_for_incident(
        incident_id, limit=limit, offset=offset
    )
    items: list[NormalizedEventRead] = []
    for link, ev in rows:
        item = NormalizedEventRead.model_validate(ev)
        item.correlation_reason = link.correlation_reason
        item.correlation_score = float(link.correlation_score)
        item.linked_at = link.linked_at
        items.append(item)

    return PaginatedResponse[NormalizedEventRead](
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )
