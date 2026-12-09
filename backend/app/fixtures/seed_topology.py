"""Canonical service topology and baseline knowledge article seed definitions."""

from typing import Any

SEED_SERVICES: list[dict[str, Any]] = [
    {
        "name": "api-gateway",
        "display_name": "API Gateway",
        "tier": "tier0",
        "owner_team": "platform-edge",
        "repository_url": "https://github.com/warroom-demo/api-gateway",
        "current_version": "v2.0.0",
        "replicas": 4,
        "metadata_json": {"language": "go", "region": "us-east-1", "previous_version": "v1.9.8"},
    },
    {
        "name": "auth-service",
        "display_name": "Authentication Service",
        "tier": "tier0",
        "owner_team": "identity-security",
        "repository_url": "https://github.com/warroom-demo/auth-service",
        "current_version": "v3.1.0",
        "replicas": 3,
        "metadata_json": {"language": "python", "region": "us-east-1", "previous_version": "v3.0.4"},
    },
    {
        "name": "checkout-service",
        "display_name": "Checkout Service",
        "tier": "tier0",
        "owner_team": "commerce-core",
        "repository_url": "https://github.com/warroom-demo/checkout-service",
        "current_version": "v2.13.4",
        "replicas": 3,
        "metadata_json": {
            "language": "python",
            "region": "us-east-1",
            "previous_version": "v2.13.4",
            "db_pool_size": 20,
        },
    },
    {
        "name": "order-service",
        "display_name": "Order Management Service",
        "tier": "tier0",
        "owner_team": "commerce-core",
        "repository_url": "https://github.com/warroom-demo/order-service",
        "current_version": "v2.4.1",
        "replicas": 3,
        "metadata_json": {"language": "java", "region": "us-east-1", "previous_version": "v2.4.0"},
    },
    {
        "name": "payment-gateway-proxy",
        "display_name": "Payment Gateway Proxy",
        "tier": "tier0",
        "owner_team": "payments",
        "repository_url": "https://github.com/warroom-demo/payment-gateway-proxy",
        "current_version": "v1.4.0",
        "replicas": 2,
        "metadata_json": {
            "language": "go",
            "region": "us-east-1",
            "previous_version": "v1.3.9",
            "feature_flags": {"payment_circuit_breaker": False},
        },
    },
    {
        "name": "inventory-service",
        "display_name": "Inventory Service",
        "tier": "tier1",
        "owner_team": "fulfillment",
        "repository_url": "https://github.com/warroom-demo/inventory-service",
        "current_version": "v1.8.2",
        "replicas": 2,
        "metadata_json": {"language": "java", "region": "us-east-1", "previous_version": "v1.8.2"},
    },
    {
        "name": "catalog-service",
        "display_name": "Catalog Service",
        "tier": "tier2",
        "owner_team": "discovery",
        "repository_url": "https://github.com/warroom-demo/catalog-service",
        "current_version": "v1.5.0",
        "replicas": 2,
        "metadata_json": {"language": "node", "region": "us-east-1", "previous_version": "v1.4.9"},
    },
    {
        "name": "analytics-worker",
        "display_name": "Analytics Batch Worker",
        "tier": "tier3",
        "owner_team": "data-platform",
        "repository_url": "https://github.com/warroom-demo/analytics-worker",
        "current_version": "v1.2.0",
        "replicas": 1,
        "metadata_json": {"language": "python", "region": "us-east-1", "previous_version": "v1.1.9"},
    },
    {
        "name": "orders-db",
        "display_name": "Orders PostgreSQL Primary",
        "tier": "tier0",
        "owner_team": "database-sre",
        "repository_url": None,
        "current_version": "16.4",
        "replicas": 1,
        "metadata_json": {"kind": "postgres", "max_connections": 50},
    },
    {
        "name": "redis-cache",
        "display_name": "Shared Redis Cluster",
        "tier": "tier1",
        "owner_team": "database-sre",
        "repository_url": None,
        "current_version": "7.2.4",
        "replicas": 2,
        "metadata_json": {"kind": "redis", "max_memory_mb": 4096},
    },
]

# Directed edges: (source_service, target_service, dependency_type, is_critical)
SEED_DEPENDENCIES: list[tuple[str, str, str, bool]] = [
    ("api-gateway", "auth-service", "auth", True),
    ("api-gateway", "checkout-service", "sync_http", True),
    ("api-gateway", "order-service", "sync_http", True),
    ("api-gateway", "catalog-service", "sync_http", False),
    ("checkout-service", "order-service", "sync_http", True),
    ("checkout-service", "orders-db", "database", True),
    ("checkout-service", "payment-gateway-proxy", "sync_http", True),
    ("order-service", "orders-db", "database", True),
    ("order-service", "payment-gateway-proxy", "sync_http", True),
    ("order-service", "inventory-service", "sync_http", True),
    ("inventory-service", "orders-db", "database", True),
    ("inventory-service", "redis-cache", "cache", False),
    ("catalog-service", "redis-cache", "cache", False),
    ("auth-service", "redis-cache", "cache", True),
    ("analytics-worker", "orders-db", "database", False),
]

BASELINE_KNOWLEDGE_ARTICLE: dict[str, Any] = {
    "title": "CoreDNS Pod Eviction & Intermittent Cluster DNS Latency Runbook",
    "summary": (
        "Baseline platform runbook documenting CoreDNS pod eviction handling during "
        "node memory pressure events in Kubernetes clusters."
    ),
    "root_cause_summary": (
        "Transient node memory pressure triggered kubelet eviction of non-guaranteed "
        "CoreDNS pods, increasing cluster-wide DNS lookup latency by 120ms."
    ),
    "resolution_summary": (
        "Set Guaranteed QoS requests/limits on CoreDNS Deployment and enable NodeLocal DNSCache."
    ),
    "prevention_actions_json": [
        "Enforce PodDisruptionBudget minAvailable=2 on coredns",
        "Configure PriorityClass system-cluster-critical for DNS pods",
    ],
    "affected_services_json": ["api-gateway"],
    "tags_json": ["dns", "kubernetes", "coredns", "runbook"],
    "chroma_doc_ids_json": [],
    "is_indexed": False,
}
