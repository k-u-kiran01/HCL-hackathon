"""Integration tests for ingestion, incidents, services, artifacts, health, metrics, and SSE."""

from httpx import AsyncClient
import pytest


@pytest.mark.asyncio
async def test_health_and_metrics_endpoints(client: AsyncClient) -> None:
    health_resp = await client.get("/health")
    assert health_resp.status_code == 200
    body = health_resp.json()
    assert body["status"] == "ok"
    assert body["db"]["status"] == "ok"

    metrics_resp = await client.get("/metrics")
    assert metrics_resp.status_code == 200
    assert "warroom_http_requests_total" in metrics_resp.text


@pytest.mark.asyncio
async def test_services_and_graph_endpoints(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/services")
    assert resp.status_code == 200
    svc_data = resp.json()
    assert svc_data["total"] == 10

    graph_resp = await client.get("/api/v1/services/graph")
    assert graph_resp.status_code == 200
    graph = graph_resp.json()
    assert len(graph["nodes"]) == 10
    assert len(graph["edges"]) == 15

    # Register a new service and dependency as admin
    create_svc = await client.post(
        "/api/v1/services",
        headers={"Authorization": "Bearer dev-admin"},
        json={
            "name": "notification-service",
            "display_name": "Notification Service",
            "tier": "tier2",
            "owner_team": "comms",
            "current_version": "v1.0.0",
            "replicas": 2,
        },
    )
    assert create_svc.status_code == 201
    new_svc_id = create_svc.json()["id"]

    order_svc = next(n for n in graph["nodes"] if n["name"] == "order-service")
    create_dep = await client.post(
        "/api/v1/services/dependencies",
        headers={"Authorization": "Bearer dev-admin"},
        json={
            "source_service_id": order_svc["id"],
            "target_service_id": new_svc_id,
            "dependency_type": "async_queue",
            "is_critical": False,
        },
    )
    assert create_dep.status_code == 201


@pytest.mark.asyncio
async def test_ingest_dedup_incident_artifact_and_forbidden_transition(
    client: AsyncClient,
) -> None:
    raw_event = {
        "source_type": "alert",
        "source_system": "prometheus",
        "event_type": "db_pool_exhausted",
        "service_name": "checkout-service",
        "severity": "sev1",
        "occurred_at": "2026-12-09T10:02:15Z",
        "trace_id": "tr-9f8e7d6c5b",
        "deployment_id": "dep-checkout-v2.14.0",
        "error_signature": "SQLAlchemyTimeoutError:QueuePoolLimitReached",
        "message": "Connection pool exhausted: 50/50 active connections, 142 waiting",
        "payload": {"active_connections": 50, "max_connections": 50, "wait_queue": 142},
    }

    r1 = await client.post(
        "/api/v1/events/ingest",
        headers={"X-API-Key": "dev-ingest-key"},
        json=raw_event,
    )
    assert r1.status_code == 201
    d1 = r1.json()
    assert d1["deduplicated"] is False
    assert d1["incident_created"] is True
    assert d1["incident_key"].startswith("INC-2026-")
    assert d1["raw_artifact_id"] is not None

    # Duplicate ingestion must return 200 OK and deduplicated=True
    r2 = await client.post(
        "/api/v1/events/ingest",
        headers={"X-API-Key": "dev-ingest-key"},
        json=raw_event,
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["deduplicated"] is True
    assert d2["event_id"] == d1["event_id"]
    assert d2["incident_id"] == d1["incident_id"]

    # Invalid API key rejected
    bad_auth = await client.post(
        "/api/v1/events/ingest",
        headers={"X-API-Key": "wrong-key"},
        json=raw_event,
    )
    assert bad_auth.status_code == 401
    assert bad_auth.json()["error"]["code"] == "UNAUTHORIZED"

    # Fetch incident detail & correlated events
    inc_id = d1["incident_id"]
    inc_detail = await client.get(f"/api/v1/incidents/{inc_id}")
    assert inc_detail.status_code == 200
    assert inc_detail.json()["summary_counts"]["events_count"] == 1
    assert inc_detail.json()["primary_service_name"] == "checkout-service"

    inc_events = await client.get(f"/api/v1/incidents/{inc_id}/events")
    assert inc_events.status_code == 200
    assert inc_events.json()["total"] == 1

    # Forbidden transition returns 409 Conflict with canonical ErrorResponse
    forbidden = await client.patch(
        f"/api/v1/incidents/{inc_id}",
        json={"status": "executing"},
    )
    assert forbidden.status_code == 409
    err = forbidden.json()["error"]
    assert err["code"] == "INVALID_STATE_TRANSITION"
    assert "request_id" in err

    # Valid transition detected -> investigating
    ok_patch = await client.patch(
        f"/api/v1/incidents/{inc_id}",
        json={"status": "investigating", "title": "Updated Checkout DB Pool Outage"},
    )
    assert ok_patch.status_code == 200
    assert ok_patch.json()["status"] == "investigating"
    assert ok_patch.json()["version"] == 2

    # Artifact metadata & download
    art_id = d1["raw_artifact_id"]
    art_meta = await client.get(f"/api/v1/artifacts/{art_id}")
    assert art_meta.status_code == 200
    assert len(art_meta.json()["sha256_checksum"]) == 64

    art_dl = await client.get(f"/api/v1/artifacts/{art_id}?download=true")
    assert art_dl.status_code == 200
    assert b"QueuePoolLimitReached" in art_dl.content


@pytest.mark.asyncio
async def test_batch_ingest_and_sse_replay_endpoint(client: AsyncClient) -> None:
    batch_payload = {
        "events": [
            {
                "source_type": "alert",
                "source_system": "prometheus",
                "event_type": "upstream_latency_spike",
                "service_name": "payment-gateway-proxy",
                "severity": "sev2",
                "occurred_at": "2026-12-09T11:00:00Z",
                "trace_id": "tr-batch-1",
                "error_signature": "UpstreamTimeout",
                "message": "Upstream timeout",
            },
            {
                "source_type": "log",
                "source_system": "loki",
                "event_type": "thread_pool_exhausted",
                "service_name": "order-service",
                "severity": "sev1",
                "occurred_at": "2026-12-09T11:00:20Z",
                "trace_id": "tr-batch-1",
                "error_signature": "ThreadPoolExhausted",
                "message": "Thread pool saturated",
            },
        ]
    }
    resp = await client.post("/api/v1/events/ingest/batch", json=batch_payload)
    assert resp.status_code == 201
    data = resp.json()
    assert data["total_received"] == 2
    assert data["ingested"] == 2
    inc_id = data["results"][0]["incident_id"]
    assert data["results"][1]["incident_id"] == inc_id

    # Verify invalid token on SSE route returns 401 Unauthorized
    bad_sse = await client.get(f"/api/v1/stream/incidents?incident_id={inc_id}&token=invalid")
    assert bad_sse.status_code == 401

    # Verify SSE endpoint replays event #2 when Last-Event-ID is event #1
    from uuid import UUID
    from app.api.routers.stream import stream_incidents

    sse_resp = await stream_incidents(
        incident_id=UUID(inc_id),
        last_event_id_query=None,
        last_event_id=f"{inc_id}:1",
    )
    assert sse_resp.media_type == "text/event-stream"
    first_chunk = await anext(sse_resp.body_iterator)
    if isinstance(first_chunk, bytes):
        first_chunk = first_chunk.decode("utf-8")
    assert f"id: {inc_id}:2" in first_chunk
    assert "event: incident.updated" in first_chunk
    await sse_resp.body_iterator.aclose()
