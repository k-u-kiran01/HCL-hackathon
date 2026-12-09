"""Prometheus observability metrics for the War Room backend."""

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

HTTP_REQUESTS_TOTAL = Counter(
    "warroom_http_requests_total",
    "Total HTTP requests processed",
    ["method", "path", "status_code"],
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "warroom_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
)

EVENTS_INGESTED_TOTAL = Counter(
    "warroom_events_ingested_total",
    "Total raw events ingested",
    ["source_type", "deduplicated"],
)

INCIDENTS_CREATED_TOTAL = Counter(
    "warroom_incidents_created_total",
    "Total incidents created",
    ["severity"],
)

INCIDENT_TRANSITIONS_TOTAL = Counter(
    "warroom_incident_transitions_total",
    "Total incident state machine transitions",
    ["from_status", "to_status"],
)

ARTIFACTS_STORED_TOTAL = Counter(
    "warroom_artifacts_stored_total",
    "Total raw artifacts persisted to storage",
    ["artifact_type"],
)

SSE_ACTIVE_CONNECTIONS = Gauge(
    "warroom_sse_active_connections",
    "Active SSE client subscriptions",
)

SSE_EVENTS_PUBLISHED_TOTAL = Counter(
    "warroom_sse_events_published_total",
    "Total SSE events broadcast to subscribers",
    ["event_type"],
)


def render_metrics() -> tuple[bytes, str]:
    """Return Prometheus exposition payload and content-type header."""
    return generate_latest(), CONTENT_TYPE_LATEST
