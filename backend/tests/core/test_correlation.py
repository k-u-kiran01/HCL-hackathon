"""Unit & DB tests for deterministic multi-signal CorrelationService."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import EventSourceType, Incident, IncidentStatus, NormalizedEvent, SeverityLevel
from app.repositories.service_repo import ServiceRepository
from app.services.correlation_service import (
    CORRELATION_THRESHOLD,
    CorrelationService,
    score_event_against_incident,
)


def _make_event(
    *,
    service_id,
    service_name: str,
    occurred_at: datetime,
    source_type: EventSourceType = EventSourceType.ALERT,
    severity: SeverityLevel = SeverityLevel.SEV2,
    trace_id: str | None = None,
    deployment_id: str | None = None,
    error_signature: str | None = None,
) -> NormalizedEvent:
    return NormalizedEvent(
        id=uuid4(),
        source_type=source_type,
        source_system="pytest",
        event_type="test_event",
        service_id=service_id,
        service_name=service_name,
        severity=severity,
        occurred_at=occurred_at,
        trace_id=trace_id,
        deployment_id=deployment_id,
        error_signature=error_signature,
        message="test message",
        dedup_hash=uuid4().hex + uuid4().hex,
        payload_json={},
    )


@pytest.mark.asyncio
async def test_all_correlation_signals_and_temporal_decay(db_session: AsyncSession) -> None:
    svc_repo = ServiceRepository(db_session)
    checkout = await svc_repo.get_by_name("checkout-service")
    orders_db = await svc_repo.get_by_name("orders-db")
    api_gw = await svc_repo.get_by_name("api-gateway")
    catalog = await svc_repo.get_by_name("catalog-service")
    analytics = await svc_repo.get_by_name("analytics-worker")
    assert checkout and orders_db and api_gw and catalog and analytics

    deps = await svc_repo.list_dependencies()
    edges = [(d.source_service_id, d.target_service_id) for d in deps]
    t0 = datetime(2026, 12, 9, 10, 0, 0, tzinfo=timezone.utc)

    seed_ev = _make_event(
        service_id=checkout.id,
        service_name=checkout.name,
        occurred_at=t0,
        trace_id="tr-999",
        deployment_id="dep-1",
        error_signature="PoolTimeout",
    )
    inc = Incident(
        id=uuid4(),
        incident_key="INC-2026-0001",
        title="Checkout pool timeout",
        summary="seed",
        status=IncidentStatus.DETECTED,
        severity=SeverityLevel.SEV2,
        primary_service_id=checkout.id,
        correlation_key="checkout-service:PoolTimeout",
        detected_at=t0,
    )

    # 1. Exact trace_id match (+0.60) + 1-hop dependency (+0.35)
    ev_trace = _make_event(
        service_id=api_gw.id,
        service_name=api_gw.name,
        occurred_at=t0 + timedelta(seconds=30),
        trace_id="tr-999",
    )
    score_trace, reason_trace = score_event_against_incident(ev_trace, inc, [seed_ev], edges)
    assert score_trace >= 0.90
    assert reason_trace == "trace_id_match"

    # 2. Deployment window match (+0.45) + 1-hop (+0.35)
    ev_deploy = _make_event(
        service_id=orders_db.id,
        service_name=orders_db.name,
        occurred_at=t0 + timedelta(minutes=2),
        deployment_id="dep-1",
    )
    score_dep, reason_dep = score_event_against_incident(ev_deploy, inc, [seed_ev], edges)
    assert score_dep >= CORRELATION_THRESHOLD
    assert reason_dep == "deployment_window_match"

    # 3. Same service + same error_signature (+0.50)
    ev_sig = _make_event(
        service_id=checkout.id,
        service_name=checkout.name,
        occurred_at=t0 + timedelta(minutes=1),
        error_signature="PoolTimeout",
    )
    score_sig, reason_sig = score_event_against_incident(ev_sig, inc, [seed_ev], edges)
    assert score_sig >= CORRELATION_THRESHOLD
    assert reason_sig == "same_service_error_signature"

    # 4. 1-hop dependency only (+0.35) vs 2-hop dependency only (+0.20)
    ev_hop1 = _make_event(
        service_id=orders_db.id,
        service_name=orders_db.name,
        occurred_at=t0 + timedelta(seconds=10),
    )
    score_hop1, reason_hop1 = score_event_against_incident(ev_hop1, inc, [seed_ev], edges)
    assert reason_hop1 == "dependency_hop_1"
    assert 0.30 <= score_hop1 < CORRELATION_THRESHOLD

    ev_hop2 = _make_event(
        service_id=catalog.id,
        service_name=catalog.name,
        occurred_at=t0 + timedelta(seconds=10),
    )
    score_hop2, reason_hop2 = score_event_against_incident(ev_hop2, inc, [seed_ev], edges)
    assert reason_hop2 == "dependency_hop_2"
    assert 0.15 <= score_hop2 < 0.25

    # 5. Temporal decay reduces score over time (25 min later)
    ev_late = _make_event(
        service_id=api_gw.id,
        service_name=api_gw.name,
        occurred_at=t0 + timedelta(minutes=25),
        trace_id="tr-999",
    )
    score_late, _ = score_event_against_incident(ev_late, inc, [seed_ev], edges)
    assert score_late < score_trace


@pytest.mark.asyncio
async def test_noise_filtering_for_low_severity_uncorrelated_event(db_session: AsyncSession) -> None:
    svc_repo = ServiceRepository(db_session)
    catalog = await svc_repo.get_by_name("catalog-service")
    assert catalog is not None

    ev = _make_event(
        service_id=catalog.id,
        service_name=catalog.name,
        occurred_at=datetime.now(timezone.utc),
        source_type=EventSourceType.LOG,
        severity=SeverityLevel.SEV4,
        error_signature="MinorCacheMiss",
    )
    db_session.add(ev)
    await db_session.flush()

    corr = CorrelationService(db_session)
    res = await corr.correlate_and_attach(ev)
    assert res.incident_id is None
    assert res.incident_created is False
    assert res.correlation_reason == "below_threshold_noise"
