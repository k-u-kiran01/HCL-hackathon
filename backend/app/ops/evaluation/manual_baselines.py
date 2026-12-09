from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ManualBaselineModel:
    scenario_id: str
    ground_truth_rca: str
    expected_primary_service: str
    expected_rca_keywords: tuple[str, ...]
    expected_action_type: str
    step_durations_seconds: dict[str, int]

    @property
    def detection_to_rca_seconds(self) -> int:
        return (
            self.step_durations_seconds.get("alert_triage", 0)
            + self.step_durations_seconds.get("log_grep", 0)
            + self.step_durations_seconds.get("dependency_trace", 0)
            + self.step_durations_seconds.get("runbook_lookup", 0)
        )

    @property
    def total_mttr_seconds(self) -> int:
        return sum(self.step_durations_seconds.values())


MANUAL_BASELINES: dict[str, ManualBaselineModel] = {
    "SCN-01": ManualBaselineModel(
        scenario_id="SCN-01",
        ground_truth_rca="Deployment dep-checkout-v2.14.0 introduced DB session leak exhausting orders-db connection pool",
        expected_primary_service="checkout-service",
        expected_rca_keywords=("pool", "checkout", "deploy", "orders-db", "leak"),
        expected_action_type="rollback_deployment",
        step_durations_seconds={
            "alert_triage": 180,
            "log_grep": 420,
            "dependency_trace": 300,
            "runbook_lookup": 240,
            "change_execution": 360,
            "recovery_verification": 180,
        },
    ),
    "SCN-02": ManualBaselineModel(
        scenario_id="SCN-02",
        ground_truth_rca="payment-gateway-proxy latency storm exhausted order-service worker threads cascading 503s",
        expected_primary_service="payment-gateway-proxy",
        expected_rca_keywords=(
            "payment",
            "timeout",
            "thread",
            "circuit",
            "order-service",
        ),
        expected_action_type="toggle_feature_flag",
        step_durations_seconds={
            "alert_triage": 210,
            "log_grep": 480,
            "dependency_trace": 360,
            "runbook_lookup": 300,
            "change_execution": 300,
            "recovery_verification": 240,
        },
    ),
    "SCN-03": ManualBaselineModel(
        scenario_id="SCN-03",
        ground_truth_rca="Config regression cfg-inv-cache-ttl-9999 disabled LRU eviction causing inventory-service OOMKills",
        expected_primary_service="inventory-service",
        expected_rca_keywords=("memory", "oom", "cache", "inventory", "lru"),
        expected_action_type="rollback_deployment",
        step_durations_seconds={
            "alert_triage": 180,
            "log_grep": 390,
            "dependency_trace": 240,
            "runbook_lookup": 270,
            "change_execution": 360,
            "recovery_verification": 300,
        },
    ),
    "SCN-04": ManualBaselineModel(
        scenario_id="SCN-04",
        ground_truth_rca="Credential-stuffing attack from 198.51.100.0/24 saturating auth-service CPU",
        expected_primary_service="auth-service",
        expected_rca_keywords=("credential", "auth", "198.51.100.0/24", "brute", "waf"),
        expected_action_type="block_ip_range",
        step_durations_seconds={
            "alert_triage": 150,
            "log_grep": 360,
            "dependency_trace": 210,
            "runbook_lookup": 240,
            "change_execution": 270,
            "recovery_verification": 180,
        },
    ),
    "SCN-01-R": ManualBaselineModel(
        scenario_id="SCN-01-R",
        ground_truth_rca="Recurring DB connection pool exhaustion on checkout-service after v2.15.0 deployment",
        expected_primary_service="checkout-service",
        expected_rca_keywords=("pool", "checkout", "deploy", "orders-db", "recurring"),
        expected_action_type="rollback_deployment",
        step_durations_seconds={
            "alert_triage": 180,
            "log_grep": 360,
            "dependency_trace": 240,
            "runbook_lookup": 180,
            "change_execution": 300,
            "recovery_verification": 180,
        },
    ),
}
