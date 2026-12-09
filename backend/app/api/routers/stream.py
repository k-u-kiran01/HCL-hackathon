"""Real-time SSE stream router with Last-Event-ID replay."""

from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import StreamingResponse

from app.core.registry import VIEWER_ROLES, registry, require_roles
from app.services.sse_broker import SSEBroker

router = APIRouter(prefix="/api/v1/stream", tags=["stream"])


@router.get("/incidents")
async def stream_incidents(
    incident_id: UUID | None = Query(default=None),
    last_event_id_query: str | None = Query(default=None, alias="last_event_id"),
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    _=Depends(require_roles(*VIEWER_ROLES)),
) -> StreamingResponse:
    broker = registry.sse_broker
    effective_last_id = last_event_id or last_event_id_query
    if isinstance(broker, SSEBroker):
        stream_iter = broker.subscribe(
            incident_id=incident_id,
            last_event_id=effective_last_id,
        )
    else:
        async def _empty_stream():
            yield ": ping\n\n"

        stream_iter = _empty_stream()

    return StreamingResponse(
        stream_iter,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
