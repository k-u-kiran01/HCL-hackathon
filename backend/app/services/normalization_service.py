"""Event normalization, signature extraction, and deterministic SHA-256 deduplication."""

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import re
from typing import Any
from uuid import UUID

from app.db.models import EventSourceType, SeverityLevel
from app.schemas.event import IngestEventRequest

_UUID_RE = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)
_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}(?:/\d{1,2})?\b")
_HEX_RE = re.compile(r"\b0x[0-9a-fA-F]+\b")
_NUM_RE = re.compile(r"\b\d+\b")
_WS_RE = re.compile(r"\s+")


@dataclass(slots=True)
class NormalizedEventCreate:
    source_type: EventSourceType
    source_system: str
    event_type: str
    service_id: UUID | None
    service_name: str
    severity: SeverityLevel
    occurred_at: datetime
    trace_id: str | None
    deployment_id: str | None
    error_signature: str
    message: str
    dedup_hash: str
    payload_json: dict[str, Any]
    raw_artifact_id: UUID | None


def extract_error_signature(message: str) -> str:
    """Normalize volatile tokens (UUIDs, IPs, hex, numbers) into a deterministic signature."""
    cleaned = _UUID_RE.sub("<UUID>", message)
    cleaned = _IPV4_RE.sub("<IP>", cleaned)
    cleaned = _HEX_RE.sub("<HEX>", cleaned)
    cleaned = _NUM_RE.sub("<NUM>", cleaned)
    cleaned = _WS_RE.sub(" ", cleaned).strip()
    return cleaned[:255]


class NormalizationService:
    """Normalize raw incoming telemetry into the canonical event schema."""

    def normalize(
        self,
        raw_event: IngestEventRequest,
        *,
        service_id: UUID | None = None,
        raw_artifact_id: UUID | None = None,
    ) -> NormalizedEventCreate:
        service_name = raw_event.service_name.strip().lower()
        source_system = raw_event.source_system.strip().lower()
        event_type = raw_event.event_type.strip().lower()

        occurred_at = raw_event.occurred_at
        if occurred_at.tzinfo is None:
            occurred_at = occurred_at.replace(tzinfo=timezone.utc)
        else:
            occurred_at = occurred_at.astimezone(timezone.utc)

        if raw_event.error_signature and raw_event.error_signature.strip():
            error_signature = raw_event.error_signature.strip()[:255]
        else:
            error_signature = extract_error_signature(raw_event.message)

        trace_id = raw_event.trace_id.strip() if raw_event.trace_id else None
        deployment_id = raw_event.deployment_id.strip() if raw_event.deployment_id else None

        time_bucket_60s = int(occurred_at.timestamp()) // 60
        dedup_input = (
            f"{raw_event.source_type.value}|{service_name}|{event_type}|"
            f"{error_signature}|{time_bucket_60s}|{trace_id or ''}"
        )
        dedup_hash = hashlib.sha256(dedup_input.encode("utf-8")).hexdigest()

        return NormalizedEventCreate(
            source_type=raw_event.source_type,
            source_system=source_system,
            event_type=event_type,
            service_id=service_id,
            service_name=service_name,
            severity=raw_event.severity,
            occurred_at=occurred_at,
            trace_id=trace_id,
            deployment_id=deployment_id,
            error_signature=error_signature,
            message=raw_event.message.strip(),
            dedup_hash=dedup_hash,
            payload_json=dict(raw_event.payload),
            raw_artifact_id=raw_artifact_id,
        )
