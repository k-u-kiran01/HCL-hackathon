"""In-memory SSE Broker with monotonic sequence numbering, replay buffer, and backpressure."""

import asyncio
from collections import defaultdict, deque
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from typing import Any
from uuid import UUID

from app.core.logging import get_logger
from app.core.metrics import SSE_ACTIVE_CONNECTIONS, SSE_EVENTS_PUBLISHED_TOTAL

logger = get_logger(__name__)

_BACKPRESSURE_SENTINEL: dict[str, Any] = {"__drop__": True}


@dataclass(slots=True, eq=False)
class _Subscriber:
    incident_id: UUID | None
    queue: asyncio.Queue[dict[str, Any]]


def format_sse_frame(envelope: dict[str, Any]) -> str:
    """Render an SSE frame matching Section 6.D contract."""
    event_id = envelope["event_id"]
    event_type = envelope["event_type"]
    data = json.dumps(envelope, default=str)
    return f"id: {event_id}\nevent: {event_type}\ndata: {data}\n\n"


class SSEBroker:
    """Thread/async-safe SSE broker supporting per-incident & global streams with replay."""

    def __init__(
        self,
        *,
        buffer_maxlen: int = 2000,
        subscriber_queue_maxsize: int = 256,
        heartbeat_seconds: float = 15.0,
    ) -> None:
        self._buffer_maxlen = buffer_maxlen
        self._subscriber_queue_maxsize = subscriber_queue_maxsize
        self._heartbeat_seconds = heartbeat_seconds
        self._lock = asyncio.Lock()
        self._seq_by_incident: dict[UUID, int] = defaultdict(int)
        self._incident_buffers: dict[UUID, deque[dict[str, Any]]] = defaultdict(
            lambda: deque(maxlen=self._buffer_maxlen)
        )
        self._global_buffer: deque[dict[str, Any]] = deque(maxlen=self._buffer_maxlen)
        self._subscribers: set[_Subscriber] = set()

    async def publish(
        self,
        incident_id: UUID,
        event_type: str,
        payload: dict[str, Any],
        actor: str = "system",
    ) -> dict[str, Any]:
        async with self._lock:
            self._seq_by_incident[incident_id] += 1
            seq = self._seq_by_incident[incident_id]
            event_id = f"{incident_id}:{seq}"
            envelope: dict[str, Any] = {
                "event_id": event_id,
                "event_type": event_type,
                "incident_id": str(incident_id),
                "sequence_no": seq,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "actor": actor,
                "payload": payload,
            }
            self._incident_buffers[incident_id].append(envelope)
            self._global_buffer.append(envelope)
            subscribers = list(self._subscribers)

        SSE_EVENTS_PUBLISHED_TOTAL.labels(event_type=event_type).inc()

        for sub in subscribers:
            if sub.incident_id is not None and sub.incident_id != incident_id:
                continue
            try:
                sub.queue.put_nowait(envelope)
            except asyncio.QueueFull:
                logger.warning("Dropping slow SSE subscriber due to full queue")
                async with self._lock:
                    self._subscribers.discard(sub)
                # Best-effort sentinel wake-up; if queue is full, consumer will drain or close
                try:
                    sub.queue.get_nowait()
                    sub.queue.put_nowait(_BACKPRESSURE_SENTINEL)
                except Exception:
                    pass

        return envelope

    def _compute_replay_locked(
        self, incident_id: UUID | None, last_event_id: str | None
    ) -> list[dict[str, Any]]:
        if not last_event_id:
            return []

        if incident_id is not None:
            try:
                _, seq_str = last_event_id.rsplit(":", 1)
                last_seq = int(seq_str)
            except ValueError:
                return []
            return [
                env
                for env in self._incident_buffers.get(incident_id, ())
                if int(env["sequence_no"]) > last_seq
            ]

        # Global stream replay: locate last_event_id in global buffer and replay subsequent events
        global_list = list(self._global_buffer)
        for idx, env in enumerate(global_list):
            if env["event_id"] == last_event_id:
                return global_list[idx + 1 :]
        return []

    async def subscribe(
        self,
        incident_id: UUID | None = None,
        last_event_id: str | None = None,
    ) -> AsyncIterator[str]:
        sub = _Subscriber(
            incident_id=incident_id,
            queue=asyncio.Queue(maxsize=self._subscriber_queue_maxsize),
        )
        async with self._lock:
            replay = self._compute_replay_locked(incident_id, last_event_id)
            self._subscribers.add(sub)
            SSE_ACTIVE_CONNECTIONS.set(len(self._subscribers))

        seen_ids: set[str] = set()
        try:
            for env in replay:
                seen_ids.add(env["event_id"])
                yield format_sse_frame(env)

            while True:
                try:
                    item = await asyncio.wait_for(
                        sub.queue.get(), timeout=self._heartbeat_seconds
                    )
                except TimeoutError:
                    yield ": ping\n\n"
                    continue

                if item.get("__drop__"):
                    break
                ev_id = item["event_id"]
                if ev_id in seen_ids:
                    continue
                seen_ids.add(ev_id)
                yield format_sse_frame(item)
        finally:
            async with self._lock:
                self._subscribers.discard(sub)
                SSE_ACTIVE_CONNECTIONS.set(len(self._subscribers))
