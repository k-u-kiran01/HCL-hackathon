"""Event ingestion router (single & batch)."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.registry import registry, require_ingest_auth
from app.schemas.event import (
    BatchIngestEventRequest,
    BatchIngestEventResponse,
    IngestEventRequest,
    IngestEventResponse,
)
from app.services.ingestion_service import IngestionService

router = APIRouter(prefix="/api/v1/events", tags=["events"])


@router.post("/ingest", response_model=IngestEventResponse, status_code=201)
async def ingest_event(
    payload: IngestEventRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
    _=Depends(require_ingest_auth()),
) -> IngestEventResponse:
    service = IngestionService(
        db,
        sse_broker=registry.sse_broker,
        audit_logger=registry.audit_logger,
    )
    result = await service.ingest_event(payload)
    if result.deduplicated:
        response.status_code = 200
    return result


@router.post("/ingest/batch", response_model=BatchIngestEventResponse, status_code=201)
async def ingest_events_batch(
    payload: BatchIngestEventRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
    _=Depends(require_ingest_auth()),
) -> BatchIngestEventResponse:
    service = IngestionService(
        db,
        sse_broker=registry.sse_broker,
        audit_logger=registry.audit_logger,
    )
    result = await service.ingest_batch(payload.events)
    if result.ingested == 0 and result.deduplicated > 0:
        response.status_code = 200
    return result
