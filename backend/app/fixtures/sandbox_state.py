"""Deterministic SandboxStateStore for synthetic infrastructure state & metrics."""

from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
from threading import RLock
from typing import Any

from app.core.config import get_settings


def _default_state() -> dict[str, Any]:
    return {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "blocked_cidrs": [],
        "rate_limits": {},
        "feature_flags": {
            "payment_circuit_breaker": False,
        },
        "services": {
            "api-gateway": {
                "version": "v2.0.0",
                "previous_version": "v1.9.8",
                "replicas": 4,
                "status": "healthy",
                "error_rate_pct": 0.1,
                "p95_latency_ms": 42.0,
                "cpu_pct": 22.0,
                "memory_pct": 38.0,
            },
            "auth-service": {
                "version": "v3.1.0",
                "previous_version": "v3.0.4",
                "replicas": 3,
                "status": "healthy",
                "error_rate_pct": 0.2,
                "p95_latency_ms": 85.0,
                "cpu_pct": 25.0,
                "memory_pct": 40.0,
                "failed_logins_per_min": 18,
            },
            "checkout-service": {
                "version": "v2.13.4",
                "previous_version": "v2.13.4",
                "replicas": 3,
                "status": "healthy",
                "error_rate_pct": 0.1,
                "p95_latency_ms": 110.0,
                "cpu_pct": 28.0,
                "memory_pct": 44.0,
                "db_pool_size": 20,
                "db_pool_timeout_ms": 5000,
            },
            "order-service": {
                "version": "v2.4.1",
                "previous_version": "v2.4.0",
                "replicas": 3,
                "status": "healthy",
                "error_rate_pct": 0.1,
                "p95_latency_ms": 95.0,
                "cpu_pct": 30.0,
                "memory_pct": 48.0,
                "thread_pool_utilization_pct": 24.0,
            },
            "payment-gateway-proxy": {
                "version": "v1.4.0",
                "previous_version": "v1.3.9",
                "replicas": 2,
                "status": "healthy",
                "error_rate_pct": 0.1,
                "p95_latency_ms": 180.0,
                "cpu_pct": 20.0,
                "memory_pct": 35.0,
            },
            "inventory-service": {
                "version": "v1.8.2",
                "previous_version": "v1.8.2",
                "replicas": 2,
                "status": "healthy",
                "error_rate_pct": 0.1,
                "p95_latency_ms": 65.0,
                "cpu_pct": 24.0,
                "memory_pct": 45.0,
                "oom_kills": 0,
                "cache_lru_enabled": True,
            },
            "catalog-service": {
                "version": "v1.5.0",
                "previous_version": "v1.4.9",
                "replicas": 2,
                "status": "healthy",
                "error_rate_pct": 0.1,
                "p95_latency_ms": 38.0,
                "cpu_pct": 18.0,
                "memory_pct": 34.0,
            },
            "analytics-worker": {
                "version": "v1.2.0",
                "previous_version": "v1.1.9",
                "replicas": 1,
                "status": "healthy",
                "error_rate_pct": 0.0,
                "p95_latency_ms": 320.0,
                "cpu_pct": 22.0,
                "memory_pct": 50.0,
            },
            "orders-db": {
                "version": "16.4",
                "previous_version": "16.4",
                "replicas": 1,
                "status": "healthy",
                "error_rate_pct": 0.0,
                "p95_latency_ms": 12.0,
                "cpu_pct": 28.0,
                "memory_pct": 55.0,
                "active_connections": 12,
                "max_connections": 50,
                "wait_queue": 0,
            },
            "redis-cache": {
                "version": "7.2.4",
                "previous_version": "7.2.4",
                "replicas": 2,
                "status": "healthy",
                "error_rate_pct": 0.0,
                "p95_latency_ms": 2.0,
                "cpu_pct": 12.0,
                "memory_pct": 32.0,
                "last_flushed_at": None,
            },
        },
    }


class SandboxStateStore:
    """Thread-safe in-memory + persisted JSON sandbox infrastructure state."""

    def __init__(self, state_path: Path | None = None) -> None:
        self._lock = RLock()
        self._state_path = state_path
        self._state: dict[str, Any] = _default_state()
        self._load_if_exists()

    @property
    def state_path(self) -> Path:
        if self._state_path is not None:
            return self._state_path
        settings = get_settings()
        return Path(settings.ARTIFACT_STORAGE_DIR) / "sandbox_state.json"

    def _load_if_exists(self) -> None:
        path = self.state_path
        if path.exists():
            try:
                loaded = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict) and "services" in loaded:
                    self._state = loaded
            except Exception:
                self._state = _default_state()

    def _persist(self) -> None:
        self._state["updated_at"] = datetime.now(timezone.utc).isoformat()
        path = self.state_path
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(self._state, indent=2), encoding="utf-8")
        tmp_path.replace(path)

    def get_state(self) -> dict[str, Any]:
        with self._lock:
            return deepcopy(self._state)

    def get_service_state(self, service_name: str) -> dict[str, Any] | None:
        with self._lock:
            svc = self._state["services"].get(service_name)
            return deepcopy(svc) if svc is not None else None

    def reset(self) -> dict[str, Any]:
        with self._lock:
            self._state = _default_state()
            self._persist()
            return deepcopy(self._state)

    def apply_scenario_degradation(self, scenario_id: str) -> dict[str, Any]:
        """Set deterministic degraded metrics matching the triggered synthetic scenario."""
        with self._lock:
            svcs = self._state["services"]
            if scenario_id == "SCN-01":
                svcs["checkout-service"].update(
                    {
                        "previous_version": "v2.13.4",
                        "version": "v2.14.0",
                        "status": "degraded",
                        "error_rate_pct": 18.5,
                        "p95_latency_ms": 4850.0,
                        "db_pool_size": 50,
                        "db_pool_timeout_ms": 500,
                    }
                )
                svcs["orders-db"].update(
                    {
                        "status": "degraded",
                        "active_connections": 50,
                        "wait_queue": 142,
                        "cpu_pct": 89.0,
                    }
                )
                svcs["api-gateway"].update(
                    {"status": "degraded", "error_rate_pct": 9.2, "p95_latency_ms": 5100.0}
                )
            elif scenario_id == "SCN-01-R":
                svcs["checkout-service"].update(
                    {
                        "previous_version": "v2.13.4",
                        "version": "v2.15.0",
                        "status": "degraded",
                        "error_rate_pct": 15.0,
                        "p95_latency_ms": 4100.0,
                    }
                )
                svcs["orders-db"].update(
                    {"status": "degraded", "active_connections": 49, "wait_queue": 98}
                )
                svcs["api-gateway"].update(
                    {"status": "degraded", "error_rate_pct": 7.5, "p95_latency_ms": 4300.0}
                )
            elif scenario_id == "SCN-02":
                self._state["feature_flags"]["payment_circuit_breaker"] = False
                svcs["payment-gateway-proxy"].update(
                    {"status": "degraded", "error_rate_pct": 14.0, "p95_latency_ms": 11800.0}
                )
                svcs["order-service"].update(
                    {
                        "status": "degraded",
                        "error_rate_pct": 21.0,
                        "p95_latency_ms": 9200.0,
                        "thread_pool_utilization_pct": 100.0,
                    }
                )
                svcs["api-gateway"].update(
                    {"status": "degraded", "error_rate_pct": 12.4, "p95_latency_ms": 8900.0}
                )
            elif scenario_id == "SCN-03":
                svcs["inventory-service"].update(
                    {
                        "previous_version": "v1.8.2",
                        "version": "v1.9.0",
                        "status": "degraded",
                        "error_rate_pct": 16.0,
                        "memory_pct": 97.0,
                        "cpu_pct": 92.0,
                        "oom_kills": 3,
                        "cache_lru_enabled": False,
                    }
                )
            elif scenario_id == "SCN-04":
                svcs["auth-service"].update(
                    {
                        "status": "degraded",
                        "error_rate_pct": 8.4,
                        "p95_latency_ms": 4200.0,
                        "cpu_pct": 96.0,
                        "failed_logins_per_min": 4800,
                    }
                )
                svcs["api-gateway"].update(
                    {"status": "degraded", "error_rate_pct": 11.2, "p95_latency_ms": 3900.0}
                )
            self._persist()
            return deepcopy(self._state)

    def apply_action(
        self, action_type: str, target_service: str, parameters: dict[str, Any]
    ) -> dict[str, Any]:
        """Mutate deterministic sandbox state when Agent 3 executes a remediation action."""
        with self._lock:
            svcs = self._state["services"]
            svc = svcs.get(target_service)
            if svc is None:
                raise KeyError(f"Unknown sandbox service: {target_service}")

            if action_type == "rollback_deployment":
                target_version = parameters.get("target_version") or svc.get("previous_version")
                svc["version"] = target_version
                svc["status"] = "healthy"
                svc["error_rate_pct"] = 0.2
                svc["p95_latency_ms"] = 115.0
                if target_service == "checkout-service":
                    svc["db_pool_size"] = 20
                    svc["db_pool_timeout_ms"] = 5000
                    svcs["orders-db"].update(
                        {"status": "healthy", "active_connections": 11, "wait_queue": 0, "cpu_pct": 26.0}
                    )
                    svcs["api-gateway"].update(
                        {"status": "healthy", "error_rate_pct": 0.1, "p95_latency_ms": 45.0}
                    )
                elif target_service == "inventory-service":
                    svc["memory_pct"] = 48.0
                    svc["cpu_pct"] = 26.0
                    svc["oom_kills"] = 0
                    svc["cache_lru_enabled"] = True

            elif action_type == "restart_service":
                svc["status"] = "healthy"
                svc["error_rate_pct"] = min(float(svc.get("error_rate_pct", 0.2)), 0.3)
                svc["memory_pct"] = min(float(svc.get("memory_pct", 45.0)), 48.0)
                svc["cpu_pct"] = min(float(svc.get("cpu_pct", 30.0)), 32.0)
                if "oom_kills" in svc:
                    svc["oom_kills"] = 0

            elif action_type == "scale_replicas":
                replicas = int(parameters.get("replicas", svc["replicas"] + 2))
                svc["replicas"] = max(1, replicas)
                svc["cpu_pct"] = max(15.0, float(svc["cpu_pct"]) * 0.5)
                svc["error_rate_pct"] = 0.2

            elif action_type == "adjust_db_pool":
                max_conns = int(parameters.get("max_connections", 100))
                svcs["orders-db"]["max_connections"] = max_conns
                svcs["orders-db"]["active_connections"] = 13
                svcs["orders-db"]["wait_queue"] = 0
                svcs["orders-db"]["status"] = "healthy"
                svcs["checkout-service"].update(
                    {"status": "healthy", "error_rate_pct": 0.2, "p95_latency_ms": 120.0}
                )
                svcs["api-gateway"].update(
                    {"status": "healthy", "error_rate_pct": 0.1, "p95_latency_ms": 48.0}
                )

            elif action_type == "flush_cache":
                svcs["redis-cache"]["last_flushed_at"] = datetime.now(timezone.utc).isoformat()
                svc["status"] = "healthy"

            elif action_type == "enable_rate_limit":
                rpm = int(parameters.get("requests_per_minute", 120))
                self._state["rate_limits"][target_service] = {"requests_per_minute": rpm}
                if target_service == "auth-service":
                    svc.update(
                        {
                            "status": "healthy",
                            "cpu_pct": 28.0,
                            "p95_latency_ms": 110.0,
                            "error_rate_pct": 0.3,
                            "failed_logins_per_min": 45,
                        }
                    )
                    svcs["api-gateway"].update(
                        {"status": "healthy", "error_rate_pct": 0.2, "p95_latency_ms": 50.0}
                    )

            elif action_type == "block_ip_range":
                cidr = str(parameters.get("cidr", ""))
                if cidr and cidr not in self._state["blocked_cidrs"]:
                    self._state["blocked_cidrs"].append(cidr)
                svcs["auth-service"].update(
                    {
                        "status": "healthy",
                        "cpu_pct": 24.0,
                        "p95_latency_ms": 92.0,
                        "error_rate_pct": 0.2,
                        "failed_logins_per_min": 15,
                    }
                )
                svcs["api-gateway"].update(
                    {"status": "healthy", "error_rate_pct": 0.1, "p95_latency_ms": 44.0}
                )

            elif action_type == "toggle_feature_flag":
                flag = str(parameters.get("flag", "payment_circuit_breaker"))
                enabled = bool(parameters.get("enabled", True))
                self._state["feature_flags"][flag] = enabled
                if flag == "payment_circuit_breaker" and enabled:
                    svcs["payment-gateway-proxy"].update(
                        {"status": "healthy", "error_rate_pct": 0.2, "p95_latency_ms": 195.0}
                    )
                    svcs["order-service"].update(
                        {
                            "status": "healthy",
                            "error_rate_pct": 0.1,
                            "p95_latency_ms": 110.0,
                            "thread_pool_utilization_pct": 28.0,
                        }
                    )
                    svcs["api-gateway"].update(
                        {"status": "healthy", "error_rate_pct": 0.1, "p95_latency_ms": 48.0}
                    )

            self._persist()
            return deepcopy(self._state)


_sandbox_store: SandboxStateStore | None = None


def get_sandbox_store() -> SandboxStateStore:
    """Return global SandboxStateStore singleton."""
    global _sandbox_store
    if _sandbox_store is None:
        _sandbox_store = SandboxStateStore()
    return _sandbox_store
