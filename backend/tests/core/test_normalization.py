"""Unit tests for NormalizationService."""

from datetime import datetime, timedelta, timezone

from app.db.models import EventSourceType, SeverityLevel
from app.schemas.event import IngestEventRequest
from app.services.normalization_service import NormalizationService, extract_error_signature


def test_error_signature_strips_volatile_tokens() -> None:
    msg = (
        "Connection failed for request 550e8400-e29b-41d4-a716-446655440000 "
        "from 10.24.12.99 port 5432 ptr 0xdeadbeef"
    )
    sig = extract_error_signature(msg)
    assert "<UUID>" in sig
    assert "<IP>" in sig
    assert "<NUM>" in sig
    assert "<HEX>" in sig
    assert "550e8400" not in sig
    assert "10.24.12.99" not in sig


def test_dedup_hash_determinism_and_utc_conversion() -> None:
    svc = NormalizationService()
    ist = timezone(timedelta(hours=5, minutes=30))
    dt_ist = datetime(2026, 12, 9, 15, 32, 15, tzinfo=ist)  # == 10:02:15 UTC
    dt_utc = datetime(2026, 12, 9, 10, 2, 45, tzinfo=timezone.utc)  # same 60s bucket

    req1 = IngestEventRequest(
        source_type=EventSourceType.ALERT,
        source_system="Prometheus",
        event_type="DB_Pool_Exhausted",
        service_name=" Checkout-Service ",
        severity=SeverityLevel.SEV1,
        occurred_at=dt_ist,
        trace_id="tr-123",
        error_signature="QueuePoolLimitReached",
        message="Pool exhausted",
    )
    req2 = IngestEventRequest(
        source_type=EventSourceType.ALERT,
        source_system="prometheus",
        event_type="db_pool_exhausted",
        service_name="checkout-service",
        severity=SeverityLevel.SEV1,
        occurred_at=dt_utc,
        trace_id="tr-123",
        error_signature="QueuePoolLimitReached",
        message="Pool exhausted (different text in same 60s bucket)",
    )

    n1 = svc.normalize(req1)
    n2 = svc.normalize(req2)

    assert n1.service_name == "checkout-service"
    assert n1.source_system == "prometheus"
    assert n1.event_type == "db_pool_exhausted"
    assert n1.occurred_at.tzinfo == timezone.utc
    assert n1.occurred_at.hour == 10
    assert n1.dedup_hash == n2.dedup_hash


def test_dedup_hash_differs_across_60s_bucket_or_trace() -> None:
    svc = NormalizationService()
    t1 = datetime(2026, 12, 9, 10, 2, 59, tzinfo=timezone.utc)
    t2 = datetime(2026, 12, 9, 10, 3, 1, tzinfo=timezone.utc)

    base = dict(
        source_type=EventSourceType.LOG,
        source_system="loki",
        event_type="timeout",
        service_name="order-service",
        severity=SeverityLevel.SEV2,
        message="Timeout calling payment proxy 10.0.0.5",
    )
    n1 = svc.normalize(IngestEventRequest(occurred_at=t1, trace_id="tr-a", **base))
    n2 = svc.normalize(IngestEventRequest(occurred_at=t2, trace_id="tr-a", **base))
    n3 = svc.normalize(IngestEventRequest(occurred_at=t1, trace_id="tr-b", **base))

    assert n1.dedup_hash != n2.dedup_hash
    assert n1.dedup_hash != n3.dedup_hash
