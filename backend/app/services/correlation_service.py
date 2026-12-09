"""Deterministic multi-signal event correlation engine (Section 11.A)."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.interfaces import AuditLoggerProtocol, SSEBrokerProtocol
from app.core.metrics import INCIDENTS_CREATED_TOTAL
from app.db.models import (
    EventSourceType,
    Incident,
    IncidentStatus,
    NormalizedEvent,
    SeverityLevel,
)
from app.repositories.event_repo import EventRepository
from app.repositories.incident_repo import IncidentRepository
from app.repositories.service_repo import ServiceRepository
from app.services.service_topology_service import compute_bfs_distances
from app.services.state_machine import IncidentStateMachine

_SEVERITY_RANK: dict[SeverityLevel, int] = {
    SeverityLevel.SEV1: 1,
    SeverityLevel.SEV2: 2,
    SeverityLevel.SEV3: 3,
    SeverityLevel.SEV4: 4,
}

CORRELATION_THRESHOLD = 0.45


@dataclass(slots=True)
class CorrelationResult:
    incident_id: UUID | None
    incident_key: str | None
    incident_created: bool
    correlation_reason: str
    correlation_score: float


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _same_service(a: NormalizedEvent, b: NormalizedEvent) -> bool:
    if a.service_id is not None and b.service_id is not None:
        return a.service_id == b.service_id
    return a.service_name.lower() == b.service_name.lower()


def score_event_against_incident(
    event: NormalizedEvent,
    incident: Incident,
    incident_events: list[NormalizedEvent],
    dependency_edges: list[tuple[UUID, UUID]],
) -> tuple[float, str]:
    """Compute deterministic multi-signal correlation score in [0.0, 1.0]."""
    event_time = _ensure_utc(event.occurred_at)
    signals: list[tuple[float, str]] = []

    # 1. Exact trace_id match (+0.60)
    if event.trace_id and any(ev.trace_id == event.trace_id for ev in incident_events):
        signals.append((0.60, "trace_id_match"))

    # 2. Exact deployment_id match within +/- 15 min (+0.45)
    if event.deployment_id:
        for ev in incident_events:
            if ev.deployment_id == event.deployment_id:
                delta = abs((event_time - _ensure_utc(ev.occurred_at)).total_seconds())
                if delta <= 900:
                    signals.append((0.45, "deployment_window_match"))
                    break

    # 3. Same service + same error_signature within +/- 10 min (+0.50)
    #    OR same service within +/- 10 min (+0.30)
    same_svc_sig = False
    same_svc_temporal = False
    for ev in incident_events:
        if _same_service(event, ev):
            delta = abs((event_time - _ensure_utc(ev.occurred_at)).total_seconds())
            if delta <= 600:
                if (
                    event.error_signature
                    and ev.error_signature
                    and event.error_signature == ev.error_signature
                ):
                    same_svc_sig = True
                    break
                same_svc_temporal = True

    if same_svc_sig:
        signals.append((0.50, "same_service_error_signature"))
    elif same_svc_temporal:
        signals.append((0.30, "same_service_temporal"))

    # 4. Service dependency graph proximity (BFS up to 2 hops)
    if event.service_id is not None and not (same_svc_sig or same_svc_temporal):
        inc_service_ids: set[UUID] = {
            ev.service_id for ev in incident_events if ev.service_id is not None
        }
        if incident.primary_service_id is not None:
            inc_service_ids.add(incident.primary_service_id)
        if inc_service_ids and event.service_id not in inc_service_ids:
            distances = compute_bfs_distances(dependency_edges, event.service_id, max_hops=2)
            hops = [distances[sid] for sid in inc_service_ids if sid in distances]
            if hops:
                min_hop = min(hops)
                if min_hop == 1:
                    signals.append((0.35, "dependency_hop_1"))
                elif min_hop == 2:
                    signals.append((0.20, "dependency_hop_2"))

    if not signals:
        return 0.0, "no_signal_match"

    raw_score = sum(weight for weight, _ in signals)
    if incident_events:
        min_delta = min(
            abs((event_time - _ensure_utc(ev.occurred_at)).total_seconds())
            for ev in incident_events
        )
    else:
        min_delta = abs((event_time - _ensure_utc(incident.detected_at)).total_seconds())

    decay = max(0.5, 1.0 - (min_delta / 1800.0) * 0.5)
    final_score = round(min(1.0, raw_score * decay), 3)

    # Primary reason = highest-weight contributing signal
    signals.sort(key=lambda item: item[0], reverse=True)
    primary_reason = signals[0][1]
    return final_score, primary_reason


def _build_incident_title(event: NormalizedEvent) -> str:
    pretty_type = event.event_type.replace("_", " ").strip().title()
    prefix = f"[{event.service_name}] {pretty_type}"
    return prefix[:300]


class CorrelationService:
    """Correlate normalized events into incidents using deterministic signals."""

    def __init__(
        self,
        db: AsyncSession,
        *,
        sse_broker: SSEBrokerProtocol | None = None,
        audit_logger: AuditLoggerProtocol | None = None,
    ) -> None:
        self.db = db
        self.incident_repo = IncidentRepository(db)
        self.event_repo = EventRepository(db)
        self.service_repo = ServiceRepository(db)
        self.sse_broker = sse_broker
        self.audit_logger = audit_logger

    async def _dependency_edges(self) -> list[tuple[UUID, UUID]]:
        deps = await self.service_repo.list_dependencies()
        return [(d.source_service_id, d.target_service_id) for d in deps]

    async def _attach_to_incident(
        self,
        incident: Incident,
        event: NormalizedEvent,
        *,
        score: float,
        reason: str,
    ) -> None:
        await self.incident_repo.link_event(
            incident.id,
            event.id,
            correlation_reason=reason,
            correlation_score=score,
        )

        # Escalate severity if incoming event is higher severity (lower numeric rank)
        escalated = False
        if _SEVERITY_RANK[event.severity] < _SEVERITY_RANK[incident.severity]:
            incident.severity = event.severity
            escalated = True

        if incident.status == IncidentStatus.DETECTED:
            await IncidentStateMachine.transition(
                self.db,
                incident,
                IncidentStatus.CORRELATING,
                actor="correlation_service",
                actor_type="system",
                sse_broker=self.sse_broker,
                audit_logger=self.audit_logger,
            )
        elif escalated or self.sse_broker is not None:
            previous_status = incident.status
            if escalated:
                incident.version += 1
                incident.updated_at = datetime.now(timezone.utc)
                await self.db.flush()
            if self.sse_broker is not None:
                await self.sse_broker.publish(
                    incident.id,
                    "incident.updated",
                    {
                        "incident_key": incident.incident_key,
                        "previous_status": previous_status.value,
                        "status": incident.status.value,
                        "severity": incident.severity.value,
                        "version": incident.version,
                    },
                    actor="correlation_service",
                )

    async def correlate_and_attach(self, event: NormalizedEvent) -> CorrelationResult:
        event_time = _ensure_utc(event.occurred_at)
        window_start = event_time - timedelta(minutes=30)

        candidates = await self.incident_repo.list_active_since(window_start)
        edges = await self._dependency_edges()
        inc_events_map = await self.incident_repo.get_events_for_incidents(
            [inc.id for inc in candidates]
        )

        best_incident: Incident | None = None
        best_score = 0.0
        best_reason = "no_signal_match"

        for inc in candidates:
            score, reason = score_event_against_incident(
                event, inc, inc_events_map.get(inc.id, []), edges
            )
            if score > best_score:
                best_score = score
                best_reason = reason
                best_incident = inc

        if best_incident is not None and best_score >= CORRELATION_THRESHOLD:
            await self._attach_to_incident(
                best_incident, event, score=best_score, reason=best_reason
            )
            return CorrelationResult(
                incident_id=best_incident.id,
                incident_key=best_incident.incident_key,
                incident_created=False,
                correlation_reason=best_reason,
                correlation_score=best_score,
            )

        # Should this standalone event seed a new incident?
        should_seed = event.severity in (
            SeverityLevel.SEV1,
            SeverityLevel.SEV2,
        ) or event.source_type in (EventSourceType.ALERT, EventSourceType.SECURITY)

        if not should_seed:
            return CorrelationResult(
                incident_id=None,
                incident_key=None,
                incident_created=False,
                correlation_reason="below_threshold_noise",
                correlation_score=best_score,
            )

        incident_key = await self.incident_repo.next_incident_key(event_time.year)
        scenario_id = (
            event.payload_json.get("scenario_id")
            if isinstance(event.payload_json, dict)
            else None
        )
        corr_key = f"{event.service_name}:{event.error_signature or event.event_type}"[:255]

        new_incident = Incident(
            incident_key=incident_key,
            title=_build_incident_title(event),
            summary=event.message,
            status=IncidentStatus.DETECTED,
            severity=event.severity,
            primary_service_id=event.service_id,
            correlation_key=corr_key,
            scenario_id=str(scenario_id) if scenario_id else None,
            detected_at=event_time,
        )
        await self.incident_repo.add(new_incident)
        await self.incident_repo.link_event(
            new_incident.id,
            event.id,
            correlation_reason="new_incident_seed",
            correlation_score=1.0,
        )

        INCIDENTS_CREATED_TOTAL.labels(severity=new_incident.severity.value).inc()

        if self.audit_logger is not None:
            await self.audit_logger.log(
                self.db,
                actor_type="system",
                actor_id="correlation_service",
                action="incident.created",
                resource_type="incident",
                resource_id=str(new_incident.id),
                incident_id=new_incident.id,
                details={
                    "incident_key": new_incident.incident_key,
                    "severity": new_incident.severity.value,
                    "primary_service": event.service_name,
                },
            )

        if self.sse_broker is not None:
            await self.sse_broker.publish(
                new_incident.id,
                "incident.created",
                {
                    "incident_key": new_incident.incident_key,
                    "title": new_incident.title,
                    "severity": new_incident.severity.value,
                    "primary_service": event.service_name,
                    "status": new_incident.status.value,
                },
                actor="correlation_service",
            )

        # Retroactive lookback: attach unattached pre-cursor events (e.g., deployments/metrics)
        lookback_since = event_time - timedelta(minutes=15)
        unattached = await self.event_repo.list_unattached_since(lookback_since)
        seed_events = [event]
        for prior_ev in unattached:
            if prior_ev.id == event.id:
                continue
            retro_score, retro_reason = score_event_against_incident(
                prior_ev, new_incident, seed_events, edges
            )
            if retro_score >= CORRELATION_THRESHOLD:
                await self._attach_to_incident(
                    new_incident, prior_ev, score=retro_score, reason=retro_reason
                )
                seed_events.append(prior_ev)

        return CorrelationResult(
            incident_id=new_incident.id,
            incident_key=new_incident.incident_key,
            incident_created=True,
            correlation_reason="new_incident_seed",
            correlation_score=1.0,
        )
