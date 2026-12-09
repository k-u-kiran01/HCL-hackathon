from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import chromadb
import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[2]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.ai.rag.chroma_client import COLLECTION_KNOWLEDGE_ARTICLES, ChromaClientWrapper
from app.ai.rag.embeddings import MockEmbeddingProvider
from app.ai.rag.retriever import KnowledgeRetriever
from app.repositories.investigation_repo import InMemoryInvestigationStore, InMemoryRecord


def build_base_topology(store: InMemoryInvestigationStore) -> dict[str, UUID]:
    svc_names = [
        ("api-gateway", "tier0"),
        ("auth-service", "tier0"),
        ("checkout-service", "tier0"),
        ("order-service", "tier0"),
        ("payment-gateway-proxy", "tier1"),
        ("inventory-service", "tier1"),
        ("catalog-service", "tier2"),
        ("analytics-worker", "tier3"),
        ("orders-db", "tier0"),
        ("redis-cache", "tier1"),
    ]
    ids: dict[str, UUID] = {}
    for name, tier in svc_names:
        sid = uuid4()
        ids[name] = sid
        store.services[sid] = InMemoryRecord(
            id=sid,
            name=name,
            display_name=name,
            tier=tier,
            owner_team="sre",
            current_version="1.0.0",
            replicas=2,
        )

    deps = [
        ("api-gateway", "checkout-service", "sync_http"),
        ("api-gateway", "order-service", "sync_http"),
        ("api-gateway", "auth-service", "auth"),
        ("checkout-service", "orders-db", "database"),
        ("order-service", "payment-gateway-proxy", "sync_http"),
        ("inventory-service", "redis-cache", "cache"),
    ]
    for src, tgt, dtype in deps:
        store.service_dependencies.append(
            InMemoryRecord(
                id=uuid4(),
                source_service_id=ids[src],
                target_service_id=ids[tgt],
                dependency_type=dtype,
                is_critical=True,
            )
        )
    return ids


def seed_scenario(store: InMemoryInvestigationStore, scenario_id: str) -> UUID:
    svc_ids = build_base_topology(store)
    now = datetime.now(timezone.utc)
    inc_id = uuid4()

    def _add_event(
        *,
        source_type: str,
        source_system: str,
        event_type: str,
        service_name: str,
        severity: str,
        message: str,
        error_signature: str | None = None,
        deployment_id: str | None = None,
        trace_id: str | None = None,
        payload_json: dict[str, Any] | None = None,
    ) -> UUID:
        ev_id = uuid4()
        art_id = uuid4()
        store.normalized_events[ev_id] = InMemoryRecord(
            id=ev_id,
            source_type=source_type,
            source_system=source_system,
            event_type=event_type,
            service_id=svc_ids.get(service_name),
            service_name=service_name,
            severity=severity,
            occurred_at=now,
            trace_id=trace_id,
            deployment_id=deployment_id,
            error_signature=error_signature,
            message=message,
            payload_json=payload_json or {},
            raw_artifact_id=art_id,
        )
        store.incident_events.append(
            InMemoryRecord(
                id=uuid4(),
                incident_id=inc_id,
                event_id=ev_id,
                correlation_reason="dependency_hop_1",
                correlation_score=0.9,
            )
        )
        return ev_id

    if scenario_id in ("SCN-01", "SCN-01-R"):
        deploy_ver = "dep-checkout-v2.15.0" if scenario_id == "SCN-01-R" else "dep-checkout-v2.14.0"
        store.incidents[inc_id] = InMemoryRecord(
            id=inc_id,
            incident_key="INC-2026-0005" if scenario_id == "SCN-01-R" else "INC-2026-0001",
            title="Checkout DB Connection Pool Exhaustion",
            summary="Checkout 504 errors after deployment",
            status="correlating",
            severity="sev1",
            primary_service_id=svc_ids["checkout-service"],
            scenario_id=scenario_id,
            version=1,
            detected_at=now,
        )
        _add_event(
            source_type="deployment",
            source_system="github_actions",
            event_type="deployment_completed",
            service_name="checkout-service",
            severity="sev2",
            deployment_id=deploy_ver,
            message=f"Deployed {deploy_ver} to checkout-service",
        )
        _add_event(
            source_type="metric",
            source_system="prometheus",
            event_type="db_pool_saturation",
            service_name="orders-db",
            severity="sev1",
            message="orders-db active connections 50/50, 142 waiting",
            payload_json={"active_connections": 50, "baseline_connections": 12, "max_connections": 50},
        )
        _add_event(
            source_type="log",
            source_system="loki",
            event_type="db_pool_exhausted",
            service_name="checkout-service",
            severity="sev1",
            trace_id="tr-9f8e7d6c5b",
            deployment_id=deploy_ver,
            error_signature="SQLAlchemyTimeoutError:QueuePoolLimitReached",
            message="SQLAlchemyTimeoutError:QueuePoolLimitReached 50/50 connections exhausted",
        )
        _add_event(
            source_type="alert",
            source_system="prometheus",
            event_type="gateway_504_surge",
            service_name="api-gateway",
            severity="sev1",
            trace_id="tr-9f8e7d6c5b",
            message="504 Gateway Timeout on /checkout",
        )
        _add_event(
            source_type="alert",
            source_system="cdn",
            event_type="cdn_404_spike",
            service_name="catalog-service",
            severity="sev3",
            message="Minor CDN 404 spike on catalog-service static assets",
        )
    elif scenario_id == "SCN-02":
        store.incidents[inc_id] = InMemoryRecord(
            id=inc_id,
            incident_key="INC-2026-0002",
            title="Cascading 503 Failure on Order Checkout Path",
            summary="payment-gateway-proxy latency storm exhausting order-service threads",
            status="correlating",
            severity="sev1",
            primary_service_id=svc_ids["order-service"],
            scenario_id="SCN-02",
            version=1,
            detected_at=now,
        )
        _add_event(
            source_type="metric",
            source_system="prometheus",
            event_type="upstream_latency_spike",
            service_name="payment-gateway-proxy",
            severity="sev1",
            message="payment-gateway-proxy p99 latency spiked from 180ms to 11800ms",
            payload_json={"p99_latency_ms": 11800, "baseline_p99_ms": 180},
        )
        _add_event(
            source_type="log",
            source_system="loki",
            event_type="thread_pool_exhausted",
            service_name="order-service",
            severity="sev1",
            error_signature="ThreadPoolExhausted",
            message="order-service worker thread pool 100% saturated waiting on payment-gateway-proxy",
        )
        _add_event(
            source_type="alert",
            source_system="prometheus",
            event_type="gateway_503_surge",
            service_name="api-gateway",
            severity="sev1",
            message="api-gateway 503 surge on /orders",
        )
        _add_event(
            source_type="metric",
            source_system="prometheus",
            event_type="backup_cpu_blip",
            service_name="analytics-worker",
            severity="sev3",
            message="Scheduled nightly backup CPU blip 78% on analytics-worker",
            payload_json={"cpu_pct": 78},
        )
    elif scenario_id == "SCN-03":
        store.incidents[inc_id] = InMemoryRecord(
            id=inc_id,
            incident_key="INC-2026-0003",
            title="Inventory Service OOMKill Crash Loop",
            summary="Heap growth to 97% after config change",
            status="correlating",
            severity="sev1",
            primary_service_id=svc_ids["inventory-service"],
            scenario_id="SCN-03",
            version=1,
            detected_at=now,
        )
        _add_event(
            source_type="deployment",
            source_system="argocd",
            event_type="config_updated",
            service_name="inventory-service",
            severity="sev2",
            deployment_id="cfg-inv-cache-ttl-9999",
            message="Applied config change cfg-inv-cache-ttl-9999 disabling SKU cache LRU eviction",
        )
        _add_event(
            source_type="metric",
            source_system="prometheus",
            event_type="memory_saturation",
            service_name="inventory-service",
            severity="sev1",
            message="inventory-service RSS memory climbed from 45% to 97%",
            payload_json={"rss_pct": 97},
        )
        _add_event(
            source_type="log",
            source_system="kubernetes",
            event_type="pod_oom_killed",
            service_name="inventory-service",
            severity="sev1",
            error_signature="OOMKilled:exit_137",
            message="Kubernetes container OOMKilled (exit 137) restart loop",
        )
        _add_event(
            source_type="log",
            source_system="redis",
            event_type="redis_reconnect",
            service_name="redis-cache",
            severity="sev4",
            message="Single transient redis-cache client reconnect warning",
        )
    elif scenario_id == "SCN-04":
        store.incidents[inc_id] = InMemoryRecord(
            id=inc_id,
            incident_key="INC-2026-0004",
            title="Auth Service Credential-Stuffing Attack Spike",
            summary="WAF brute-force anomaly and auth CPU saturation",
            status="correlating",
            severity="sev1",
            primary_service_id=svc_ids["auth-service"],
            scenario_id="SCN-04",
            version=1,
            detected_at=now,
        )
        _add_event(
            source_type="security",
            source_system="waf",
            event_type="BruteForceAuthSpike",
            service_name="auth-service",
            severity="sev1",
            message="WAF alert BruteForceAuthSpike from CIDR 198.51.100.0/24 targeting /oauth/token (99.1% failure)",
            payload_json={"source_cidr": "198.51.100.0/24", "endpoint": "/oauth/token", "failure_ratio": 0.991},
        )
        _add_event(
            source_type="metric",
            source_system="prometheus",
            event_type="cpu_saturation",
            service_name="auth-service",
            severity="sev1",
            message="auth-service CPU at 96%, token latency 4.2s",
            payload_json={"cpu_pct": 96},
        )
        _add_event(
            source_type="alert",
            source_system="prometheus",
            event_type="gateway_401_429_spike",
            service_name="api-gateway",
            severity="sev2",
            message="api-gateway 401/429 spike on /oauth/token",
        )
        _add_event(
            source_type="metric",
            source_system="prometheus",
            event_type="traffic_increase",
            service_name="catalog-service",
            severity="sev4",
            message="Normal +18% marketing campaign GET traffic 200 OK on catalog-service",
        )
    else:
        raise ValueError(f"Unknown scenario {scenario_id}")

    return inc_id


@pytest.fixture
def ephemeral_retriever(tmp_path: Path) -> KnowledgeRetriever:
    client = chromadb.PersistentClient(path=str(tmp_path / "chroma_test"))
    wrapper = ChromaClientWrapper(
        client=client,
        embedding_provider=MockEmbeddingProvider(),
    )
    return KnowledgeRetriever(chroma_client=wrapper)


def seed_scn01_knowledge_article(
    store: InMemoryInvestigationStore,
    retriever: KnowledgeRetriever,
) -> UUID:
    article_id = uuid4()
    raw_artifact_id = uuid4()
    store.knowledge_articles[article_id] = InMemoryRecord(
        id=article_id,
        incident_id=None,
        title="Postmortem: Checkout DB Connection Pool Exhaustion (dep-checkout-v2.14.0)",
        summary="Unclosed SQLAlchemy sessions after checkout deployment exhausted orders-db pool.",
        root_cause_summary="Deployment dep-checkout-v2.14.0 introduced an unclosed DB session leak exhausting orders-db.",
        resolution_summary="Rolled back checkout-service to v2.13.4 and verified orders-db active connections < 15.",
        is_indexed=True,
        raw_artifact_id=raw_artifact_id,
    )
    retriever.chroma_client.upsert_chunks(
        COLLECTION_KNOWLEDGE_ARTICLES,
        ids=[f"ka:{article_id}:chunk:0"],
        documents=[
            "## Root Cause\nDeployment dep-checkout-v2.14.0 on checkout-service leaked SQLAlchemy DB sessions "
            "causing QueuePoolLimitReached on orders-db.\n## Resolution\nRollback checkout-service deployment."
        ],
        metadatas=[
            {
                "article_id": str(article_id),
                "incident_id": "",
                "raw_artifact_id": str(raw_artifact_id),
                "title": "Postmortem: Checkout DB Connection Pool Exhaustion (dep-checkout-v2.14.0)",
                "root_cause_summary": "Deployment dep-checkout-v2.14.0 introduced an unclosed DB session leak on orders-db.",
                "resolution_summary": "Rollback checkout-service deployment to v2.13.4.",
                "affected_services": "checkout-service,orders-db,api-gateway",
                "primary_service": "checkout-service",
                "severity": "sev1",
                "tags": "db_pool,deployment,rollback",
                "section": "root_cause",
                "created_at_epoch": 1765270000,
            }
        ],
    )
    return article_id
