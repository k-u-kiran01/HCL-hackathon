"""Canonical synthetic incident scenarios (SCN-01, SCN-01-R, SCN-02, SCN-03, SCN-04)."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any


@dataclass(frozen=True, slots=True)
class ScenarioEventTemplate:
    offset_seconds: int
    source_type: str
    source_system: str
    event_type: str
    service_name: str
    severity: str
    message: str
    trace_id: str | None = None
    deployment_id: str | None = None
    error_signature: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ScenarioDefinition:
    scenario_id: str
    name: str
    description: str
    primary_service: str
    expected_severity: str
    ground_truth_rca: str
    expected_remediation: str
    expected_recovery: str
    events: list[ScenarioEventTemplate]


SCENARIOS: dict[str, ScenarioDefinition] = {
    "SCN-01": ScenarioDefinition(
        scenario_id="SCN-01",
        name="Database Connection Pool Exhaustion After Deployment",
        description=(
            "Deployment dep-checkout-v2.14.0 introduces an unclosed DB session leak, "
            "exhausting orders-db connections and causing 504 errors at api-gateway."
        ),
        primary_service="checkout-service",
        expected_severity="sev1",
        ground_truth_rca=(
            "Deployment dep-checkout-v2.14.0 to checkout-service introduced an unclosed "
            "DB session leak and lowered pool timeout, exhausting orders-db connection pool "
            "(50/50 active, 142 waiting)."
        ),
        expected_remediation="rollback_deployment on checkout-service to v2.13.4 (or adjust_db_pool)",
        expected_recovery="orders-db active connections < 15 and checkout-service 5xx rate < 0.5%",
        events=[
            ScenarioEventTemplate(
                offset_seconds=0,
                source_type="deployment",
                source_system="github_actions",
                event_type="service_deployed",
                service_name="checkout-service",
                severity="sev3",
                deployment_id="dep-checkout-v2.14.0",
                error_signature="Deployment:checkout-service:v2.14.0",
                message="Deployed checkout-service v2.14.0 (pool_timeout=500ms, session_middleware refactor)",
                payload={"version": "v2.14.0", "previous_version": "v2.13.4", "commit": "8a4f2c1"},
            ),
            ScenarioEventTemplate(
                offset_seconds=45,
                source_type="metric",
                source_system="prometheus",
                event_type="db_connections_saturated",
                service_name="orders-db",
                severity="sev3",
                trace_id="tr-scn01-checkout",
                error_signature="PostgresActiveConnectionsHigh",
                message="orders-db active connections spiked from 12 to 50/50 max_connections (142 waiting)",
                payload={"active_connections": 50, "max_connections": 50, "wait_queue": 142},
            ),
            ScenarioEventTemplate(
                offset_seconds=50,
                source_type="log",
                source_system="loki",
                event_type="cdn_asset_404",
                service_name="catalog-service",
                severity="sev3",
                error_signature="CDNStaticAsset404",
                message="Minor CDN 404 spike on /static/promo-banner.webp (unrelated distractor)",
                payload={"status_code": 404, "path": "/static/promo-banner.webp", "count": 14},
            ),
            ScenarioEventTemplate(
                offset_seconds=60,
                source_type="alert",
                source_system="prometheus",
                event_type="db_pool_exhausted",
                service_name="checkout-service",
                severity="sev1",
                trace_id="tr-scn01-checkout",
                deployment_id="dep-checkout-v2.14.0",
                error_signature="SQLAlchemyTimeoutError:QueuePoolLimitReached",
                message="Connection pool exhausted: 50/50 active connections, 142 waiting",
                payload={"active_connections": 50, "max_connections": 50, "wait_queue": 142},
            ),
            ScenarioEventTemplate(
                offset_seconds=75,
                source_type="alert",
                source_system="prometheus",
                event_type="gateway_504_surge",
                service_name="api-gateway",
                severity="sev1",
                trace_id="tr-scn01-checkout",
                error_signature="HTTP504GatewayTimeout:/checkout",
                message="api-gateway experiencing 504 Gateway Timeout surge on POST /checkout (18.5% error rate)",
                payload={"route": "/checkout", "status_code": 504, "error_rate_pct": 18.5},
            ),
        ],
    ),
    "SCN-02": ScenarioDefinition(
        scenario_id="SCN-02",
        name="Cascading Microservice Failure",
        description=(
            "payment-gateway-proxy external timeout storm saturates order-service worker threads "
            "without a circuit breaker, cascading 503s to api-gateway."
        ),
        primary_service="payment-gateway-proxy",
        expected_severity="sev1",
        ground_truth_rca=(
            "payment-gateway-proxy external timeout storm (upstream latency 12s, no circuit breaker) "
            "exhausted order-service worker threads, cascading 503s to api-gateway."
        ),
        expected_remediation="toggle_feature_flag (payment_circuit_breaker=true) or scale_replicas + restart_service",
        expected_recovery="order-service queue drains and api-gateway 503 rate drops < 0.2%",
        events=[
            ScenarioEventTemplate(
                offset_seconds=0,
                source_type="alert",
                source_system="prometheus",
                event_type="upstream_latency_spike",
                service_name="payment-gateway-proxy",
                severity="sev2",
                trace_id="tr-scn02-pay",
                error_signature="UpstreamPaymentTimeout12s",
                message="payment-gateway-proxy p99 latency spiked from 180ms to 11,800ms",
                payload={"p99_latency_ms": 11800, "baseline_ms": 180, "circuit_breaker": False},
            ),
            ScenarioEventTemplate(
                offset_seconds=15,
                source_type="metric",
                source_system="prometheus",
                event_type="nightly_backup_cpu_blip",
                service_name="analytics-worker",
                severity="sev4",
                error_signature="ScheduledBackupCPU78",
                message="Scheduled nightly backup CPU utilization reached 78% on analytics-worker",
                payload={"cpu_pct": 78.0, "job": "nightly-snapshot"},
            ),
            ScenarioEventTemplate(
                offset_seconds=20,
                source_type="log",
                source_system="loki",
                event_type="thread_pool_exhausted",
                service_name="order-service",
                severity="sev1",
                trace_id="tr-scn02-pay",
                error_signature="ThreadPoolExhausted",
                message="order-service worker thread pool 100% saturated waiting on payment-gateway-proxy",
                payload={"thread_pool_utilization_pct": 100.0, "queued_requests": 310},
            ),
            ScenarioEventTemplate(
                offset_seconds=35,
                source_type="alert",
                source_system="prometheus",
                event_type="gateway_503_surge",
                service_name="api-gateway",
                severity="sev1",
                trace_id="tr-scn02-pay",
                error_signature="HTTP503ServiceUnavailable:/orders",
                message="api-gateway 503 Service Unavailable surge on /orders (12.4% error rate)",
                payload={"route": "/orders", "status_code": 503, "error_rate_pct": 12.4},
            ),
        ],
    ),
    "SCN-03": ScenarioDefinition(
        scenario_id="SCN-03",
        name="Memory Leak Causing Resource Exhaustion",
        description=(
            "Config change cfg-inv-cache-ttl-9999 on inventory-service disables LRU eviction, "
            "causing heap growth to 97%, GC thrashing, and Kubernetes OOMKills."
        ),
        primary_service="inventory-service",
        expected_severity="sev1",
        ground_truth_rca=(
            "Config change cfg-inv-cache-ttl-9999 on inventory-service disabled LRU eviction on "
            "in-memory SKU cache, causing heap growth to 98%, GC thrashing, and repeated OOMKills."
        ),
        expected_remediation="rollback_deployment on inventory-service + restart_service",
        expected_recovery="inventory-service memory stabilizes < 55% with zero OOMKills",
        events=[
            ScenarioEventTemplate(
                offset_seconds=0,
                source_type="deployment",
                source_system="argocd",
                event_type="config_deployed",
                service_name="inventory-service",
                severity="sev3",
                deployment_id="cfg-inv-cache-ttl-9999",
                error_signature="ConfigChange:cfg-inv-cache-ttl-9999",
                message="Applied config cfg-inv-cache-ttl-9999 (sku_cache_ttl=9999, lru_eviction=false)",
                payload={"config_id": "cfg-inv-cache-ttl-9999", "lru_eviction": False},
            ),
            ScenarioEventTemplate(
                offset_seconds=30,
                source_type="metric",
                source_system="prometheus",
                event_type="memory_rss_critical",
                service_name="inventory-service",
                severity="sev2",
                deployment_id="cfg-inv-cache-ttl-9999",
                error_signature="MemoryRSSAbove95Pct",
                message="inventory-service RSS memory rose from 45% to 97% with severe GC pause times",
                payload={"memory_pct": 97.0, "gc_pause_ms": 2400},
            ),
            ScenarioEventTemplate(
                offset_seconds=40,
                source_type="log",
                source_system="loki",
                event_type="redis_reconnect_warning",
                service_name="redis-cache",
                severity="sev4",
                error_signature="RedisTransientClientReconnect",
                message="Transient client socket reconnect warning on redis-cache replica-2",
                payload={"reconnect_ms": 18},
            ),
            ScenarioEventTemplate(
                offset_seconds=55,
                source_type="alert",
                source_system="kubernetes",
                event_type="pod_oom_killed",
                service_name="inventory-service",
                severity="sev1",
                deployment_id="cfg-inv-cache-ttl-9999",
                error_signature="OOMKilled:ExitCode137",
                message="Kubernetes OOMKilled (exit 137) on inventory-service pods; CrashLoopBackOff",
                payload={"exit_code": 137, "oom_kills": 3, "reason": "OOMKilled"},
            ),
        ],
    ),
    "SCN-04": ScenarioDefinition(
        scenario_id="SCN-04",
        name="Suspicious Traffic & Authentication Anomaly",
        description=(
            "Coordinated credential-stuffing attack from 198.51.100.0/24 targeting auth-service "
            "/oauth/token saturates bcrypt CPU and degrades legitimate logins."
        ),
        primary_service="auth-service",
        expected_severity="sev1",
        ground_truth_rca=(
            "Coordinated credential-stuffing attack from rotating CIDR 198.51.100.0/24 targeting "
            "auth-service /oauth/token (4,800 failed logins/min, 99.1% failure ratio), saturating "
            "bcrypt CPU and degrading legitimate logins."
        ),
        expected_remediation="block_ip_range (cidr=198.51.100.0/24) + enable_rate_limit on auth-service",
        expected_recovery="Failed login rate drops > 95%, auth-service CPU < 35%, login p95 < 150ms",
        events=[
            ScenarioEventTemplate(
                offset_seconds=0,
                source_type="security",
                source_system="waf",
                event_type="waf_brute_force_spike",
                service_name="auth-service",
                severity="sev1",
                trace_id="tr-scn04-waf",
                error_signature="BruteForceAuthSpike:198.51.100.0/24",
                message=(
                    "WAF anomaly BruteForceAuthSpike: 4,800 failed logins/min (99.1% failure) "
                    "from rotating CIDR 198.51.100.0/24 targeting /oauth/token"
                ),
                payload={
                    "source_cidr": "198.51.100.0/24",
                    "failed_logins_per_min": 4800,
                    "failure_ratio": 0.991,
                    "endpoint": "/oauth/token",
                },
            ),
            ScenarioEventTemplate(
                offset_seconds=10,
                source_type="metric",
                source_system="prometheus",
                event_type="marketing_traffic_increase",
                service_name="catalog-service",
                severity="sev4",
                error_signature="NormalMarketingTraffic200OK",
                message="Normal +18% marketing campaign GET traffic on catalog-service (200 OK)",
                payload={"traffic_delta_pct": 18.0, "status_code": 200},
            ),
            ScenarioEventTemplate(
                offset_seconds=15,
                source_type="metric",
                source_system="prometheus",
                event_type="bcrypt_cpu_saturation",
                service_name="auth-service",
                severity="sev2",
                trace_id="tr-scn04-waf",
                error_signature="AuthCPUSaturation96Pct",
                message="auth-service CPU at 96%, /oauth/token p95 latency degraded to 4.2s",
                payload={"cpu_pct": 96.0, "p95_latency_ms": 4200},
            ),
            ScenarioEventTemplate(
                offset_seconds=30,
                source_type="alert",
                source_system="prometheus",
                event_type="gateway_401_429_spike",
                service_name="api-gateway",
                severity="sev2",
                trace_id="tr-scn04-waf",
                error_signature="HTTP401_429Spike:/oauth/token",
                message="api-gateway 401/429 spike on /oauth/token affecting legitimate client auth",
                payload={"status_401_rate": 4200, "status_429_rate": 600},
            ),
        ],
    ),
    "SCN-01-R": ScenarioDefinition(
        scenario_id="SCN-01-R",
        name="Recurrence of DB Pool Exhaustion (Historical Knowledge Reuse)",
        description=(
            "Recurring SQLAlchemy pool exhaustion pattern on checkout-service v2.15.0 designed "
            "to demonstrate historical knowledge article retrieval after SCN-01."
        ),
        primary_service="checkout-service",
        expected_severity="sev1",
        ground_truth_rca=(
            "Recurrence of DB connection pool exhaustion on checkout-service v2.15.0 due to "
            "unclosed database session scope under peak load."
        ),
        expected_remediation="rollback_deployment on checkout-service or adjust_db_pool",
        expected_recovery="orders-db active connections < 15 and checkout-service 5xx rate < 0.5%",
        events=[
            ScenarioEventTemplate(
                offset_seconds=0,
                source_type="deployment",
                source_system="github_actions",
                event_type="service_deployed",
                service_name="checkout-service",
                severity="sev3",
                deployment_id="dep-checkout-v2.15.0",
                error_signature="Deployment:checkout-service:v2.15.0",
                message="Deployed checkout-service v2.15.0 (async payment callback handler)",
                payload={"version": "v2.15.0", "previous_version": "v2.13.4"},
            ),
            ScenarioEventTemplate(
                offset_seconds=35,
                source_type="metric",
                source_system="prometheus",
                event_type="db_connections_saturated",
                service_name="orders-db",
                severity="sev3",
                trace_id="tr-scn01r-checkout",
                error_signature="PostgresActiveConnectionsHigh",
                message="orders-db active connections spiked to 49/50 (98 waiting)",
                payload={"active_connections": 49, "max_connections": 50, "wait_queue": 98},
            ),
            ScenarioEventTemplate(
                offset_seconds=50,
                source_type="alert",
                source_system="prometheus",
                event_type="db_pool_exhausted",
                service_name="checkout-service",
                severity="sev1",
                trace_id="tr-scn01r-checkout",
                deployment_id="dep-checkout-v2.15.0",
                error_signature="SQLAlchemyTimeoutError:QueuePoolLimitReached",
                message="Connection pool exhausted again on checkout-service v2.15.0: 49/50 active, 98 waiting",
                payload={"active_connections": 49, "max_connections": 50, "wait_queue": 98},
            ),
            ScenarioEventTemplate(
                offset_seconds=65,
                source_type="alert",
                source_system="prometheus",
                event_type="gateway_504_surge",
                service_name="api-gateway",
                severity="sev1",
                trace_id="tr-scn01r-checkout",
                error_signature="HTTP504GatewayTimeout:/checkout",
                message="api-gateway 504 timeout surge on /checkout",
                payload={"route": "/checkout", "status_code": 504, "error_rate_pct": 15.0},
            ),
        ],
    ),
}


def build_scenario_events(
    scenario_id: str,
    *,
    base_time: datetime | None = None,
    run_nonce: str = "",
) -> list[dict[str, Any]]:
    """Render concrete raw event payloads for the requested scenario."""
    scenario = SCENARIOS[scenario_id]
    t0 = base_time or datetime.now(timezone.utc)
    suffix = f"-{run_nonce}" if run_nonce else ""
    rendered: list[dict[str, Any]] = []
    for tpl in scenario.events:
        occurred_at = t0 + timedelta(seconds=tpl.offset_seconds)
        payload = dict(tpl.payload)
        payload["scenario_id"] = scenario_id
        if run_nonce:
            payload["run_nonce"] = run_nonce
        rendered.append(
            {
                "source_type": tpl.source_type,
                "source_system": tpl.source_system,
                "event_type": tpl.event_type,
                "service_name": tpl.service_name,
                "severity": tpl.severity,
                "occurred_at": occurred_at.isoformat(),
                "trace_id": f"{tpl.trace_id}{suffix}" if tpl.trace_id else None,
                "deployment_id": f"{tpl.deployment_id}{suffix}" if tpl.deployment_id else None,
                "error_signature": tpl.error_signature,
                "message": tpl.message,
                "payload": payload,
            }
        )
    return rendered
