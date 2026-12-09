"""Event ingestion pipeline: Artifact -> Normalize -> Dedup -> Persist -> Correlate."""

from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.interfaces import AuditLoggerProtocol, SSEBrokerProtocol
from app.core.metrics import EVENTS_INGESTED_TOTAL
from app.db.models import ArtifactType, EventSourceType, NormalizedEvent
from app.repositories.event_repo import EventRepository
from app.repositories.incident_repo import IncidentRepository
from app.repositories.service_repo import ServiceRepository
from app.schemas.event import (
    BatchIngestEventResponse,
    IngestEventRequest,
    IngestEventResponse,
)
from app.services.artifact_service import ArtifactService
from app.services.correlation_service import CorrelationService
from app.services.normalization_service import NormalizationService

_SOURCE_TO_ARTIFACT_TYPE: dict[EventSourceType, ArtifactType] = {
    EventSourceType.ALERT: ArtifactType.ALERT_PAYLOAD,
    EventSourceType.METRIC: ArtifactType.METRIC_SNAPSHOT,
    EventSourceType.SECURITY: ArtifactType.SECURITY_TRACE,
    EventSourceType.LOG: ArtifactType.RAW_LOG,
    EventSourceType.DEPLOYMENT: ArtifactType.RAW_LOG,
    EventSourceType.TRACE: ArtifactType.RAW_LOG,
}


class IngestionService:
    """Coordinates raw artifact storage, normalization, deduplication, and correlation."""

    def __init__(
        self,
        db: AsyncSession,
        *,
        sse_broker: SSEBrokerProtocol | None = None,
        audit_logger: AuditLoggerProtocol | None = None,
        artifact_storage_dir: Path | None = None,
    ) -> None:
        self.db = db
        self.service_repo = ServiceRepository(db)
        self.event_repo = EventRepository(db)
        self.incident_repo = IncidentRepository(db)
        self.artifact_service = ArtifactService(db, storage_dir=artifact_storage_dir)
        self.normalization_service = NormalizationService()
        self.correlation_service = CorrelationService(
            db, sse_broker=sse_broker, audit_logger=audit_logger
        )

    async def ingest_event(
        self, raw_event: IngestEventRequest, *, auto_commit: bool = True
    ) -> IngestEventResponse:
        service_name = raw_event.service_name.strip().lower()
        service = await self.service_repo.get_by_name(service_name)
        service_id = service.id if service is not None else None

        normalized = self.normalization_service.normalize(
            raw_event,
            service_id=service_id,
            raw_artifact_id=None,
        )

        # Idempotent deduplication check
        existing = await self.event_repo.get_by_dedup_hash(normalized.dedup_hash)
        if existing is not None:
            EVENTS_INGESTED_TOTAL.labels(
                source_type=raw_event.source_type.value,
                deduplicated="true",
            ).inc()
            link = await self.event_repo.get_latest_incident_link_for_event(existing.id)
            inc_key: str | None = None
            if link is not None:
                inc = await self.incident_repo.get(link.incident_id)
                inc_key = inc.incident_key if inc is not None else None
            return IngestEventResponse(
                event_id=existing.id,
                deduplicated=True,
                incident_id=link.incident_id if link is not None else None,
                incident_key=inc_key,
                incident_created=False,
                correlation_reason=link.correlation_reason if link is not None else None,
                correlation_score=float(link.correlation_score) if link is not None else None,
                raw_artifact_id=existing.raw_artifact_id,
            )

        # Persist raw payload artifact on disk
        artifact_type = _SOURCE_TO_ARTIFACT_TYPE.get(
            raw_event.source_type, ArtifactType.RAW_LOG
        )
        raw_payload = raw_event.model_dump(mode="json")
        artifact = await self.artifact_service.store_json(
            artifact_type,
            raw_payload,
            metadata={
                "source_type": raw_event.source_type.value,
                "source_system": normalized.source_system,
                "service_name": normalized.service_name,
                "dedup_hash": normalized.dedup_hash,
            },
        )

        event = NormalizedEvent(
            source_type=normalized.source_type,
            source_system=normalized.source_system,
            event_type=normalized.event_type,
            service_id=normalized.service_id,
            service_name=normalized.service_name,
            severity=normalized.severity,
            occurred_at=normalized.occurred_at,
            trace_id=normalized.trace_id,
            deployment_id=normalized.deployment_id,
            error_signature=normalized.error_signature,
            message=normalized.message,
            dedup_hash=normalized.dedup_hash,
            payload_json=normalized.payload_json,
            raw_artifact_id=artifact.id,
        )
        await self.event_repo.add(event)

        EVENTS_INGESTED_TOTAL.labels(
            source_type=raw_event.source_type.value,
            deduplicated="false",
        ).inc()

        corr_result = await self.correlation_service.correlate_and_attach(event)

        if auto_commit:
            await self.db.commit()

        return IngestEventResponse(
            event_id=event.id,
            deduplicated=False,
            incident_id=corr_result.incident_id,
            incident_key=corr_result.incident_key,
            incident_created=corr_result.incident_created,
            correlation_reason=corr_result.correlation_reason,
            correlation_score=corr_result.correlation_score,
            raw_artifact_id=artifact.id,
        )

    async def ingest_batch(
        self, events: list[IngestEventRequest]
    ) -> BatchIngestEventResponse:
        results: list[IngestEventResponse] = []
        ingested_count = 0
        dedup_count = 0
        for ev in events:
            res = await self.ingest_event(ev, auto_commit=False)
            results.append(res)
            if res.deduplicated:
                dedup_count += 1
            else:
                ingested_count += 1
        await self.db.commit()
        return BatchIngestEventResponse(
            total_received=len(events),
            ingested=ingested_count,
            deduplicated=dedup_count,
            results=results,
        )
