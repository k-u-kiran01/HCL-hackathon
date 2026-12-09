"""Unit tests for SSEBroker (fan-out, Last-Event-ID replay, monotonicity, backpressure)."""

import asyncio
import json
from uuid import uuid4

import pytest

from app.services.sse_broker import SSEBroker


def _parse_sse_data(frame: str) -> dict:
    for line in frame.splitlines():
        if line.startswith("data: "):
            return json.loads(line[len("data: ") :])
    raise AssertionError(f"Missing data line in frame: {frame!r}")


@pytest.mark.asyncio
async def test_sse_monotonicity_fanout_and_last_event_id_replay() -> None:
    broker = SSEBroker(heartbeat_seconds=0.2)
    inc_id = uuid4()

    # Publish 3 events before subscriber joins
    e1 = await broker.publish(inc_id, "incident.created", {"n": 1})
    e2 = await broker.publish(inc_id, "incident.updated", {"n": 2})
    e3 = await broker.publish(inc_id, "investigation.started", {"n": 3})

    assert e1["sequence_no"] == 1
    assert e2["sequence_no"] == 2
    assert e3["sequence_no"] == 3
    assert e1["event_id"] == f"{inc_id}:1"

    # Subscribe with Last-Event-ID = inc:1 -> should replay 2 and 3, then stream 4
    stream = broker.subscribe(incident_id=inc_id, last_event_id=e1["event_id"])
    f2 = await anext(stream)
    f3 = await anext(stream)
    assert _parse_sse_data(f2)["sequence_no"] == 2
    assert _parse_sse_data(f3)["sequence_no"] == 3

    await broker.publish(inc_id, "agent.started", {"n": 4})
    f4 = await anext(stream)
    assert _parse_sse_data(f4)["sequence_no"] == 4

    # Heartbeat on idle
    ping = await anext(stream)
    assert ping == ": ping\n\n"
    await stream.aclose()


@pytest.mark.asyncio
async def test_sse_global_replay_and_backpressure() -> None:
    broker = SSEBroker(subscriber_queue_maxsize=2, heartbeat_seconds=0.5)
    inc_a = uuid4()
    inc_b = uuid4()

    ev1 = await broker.publish(inc_a, "incident.created", {"a": 1})
    await broker.publish(inc_b, "incident.created", {"b": 2})

    global_stream = broker.subscribe(incident_id=None, last_event_id=ev1["event_id"])
    replayed = await anext(global_stream)
    assert _parse_sse_data(replayed)["incident_id"] == str(inc_b)

    # Overflow subscriber queue (maxsize=2) -> publisher must not block
    for i in range(5):
        await broker.publish(inc_a, "agent.completed", {"i": i})

    # Wait briefly to verify no deadlock
    await asyncio.sleep(0.01)
    await global_stream.aclose()
