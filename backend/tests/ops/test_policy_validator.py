from __future__ import annotations

from types import SimpleNamespace

from app.ops.remediation.catalog import compute_parameters_sha256
from app.ops.remediation.policy_validator import PolicyValidator


def _make_action(action_type: str, params: dict, rollback: dict | None = None):
    return SimpleNamespace(
        action_type=action_type,
        parameters_json=params,
        parameters_sha256=compute_parameters_sha256(params),
        rollback_plan_json={"steps": ["revert"]} if rollback is None else rollback,
    )


def _make_service(tier: str = "tier0", current_version: str = "v2.14.0"):
    return SimpleNamespace(tier=tier, current_version=current_version)


def test_allowlisted_valid_actions_pass():
    validator = PolicyValidator()
    svc = _make_service()

    valid_cases = [
        ("rollback_deployment", {"target_version": "v2.13.4", "reason": "DB leak"}),
        ("restart_service", {"rolling": True, "max_unavailable": 1}),
        ("scale_replicas", {"desired_replicas": 4}),
        ("adjust_db_pool", {"max_pool_size": 80, "pool_timeout_sec": 15}),
        ("flush_cache", {"key_prefix": "session:"}),
        (
            "enable_rate_limit",
            {"requests_per_minute": 1200, "endpoint": "/oauth/token"},
        ),
        ("block_ip_range", {"cidr": "198.51.100.0/24", "ttl_minutes": 60}),
        (
            "toggle_feature_flag",
            {"flag_name": "payment_circuit_breaker", "enabled": True},
        ),
    ]
    for action_type, params in valid_cases:
        res = validator.validate(_make_action(action_type, params), svc)
        assert res.passed, f"Expected {action_type} to pass, got {res.violations}"


def test_policy_blocks_dangerous_and_non_allowlisted_actions():
    validator = PolicyValidator()
    tier0_svc = _make_service(tier="tier0", current_version="v2.14.0")

    # Non-allowlisted action
    r1 = validator.validate(
        _make_action("drop_database", {"name": "orders"}), tier0_svc
    )
    assert not r1.passed

    # 0.0.0.0/0 CIDR blocked
    r2 = validator.validate(
        _make_action("block_ip_range", {"cidr": "0.0.0.0/0", "ttl_minutes": 60}),
        tier0_svc,
    )
    assert not r2.passed

    # Broad /8 CIDR blocked
    r3 = validator.validate(
        _make_action("block_ip_range", {"cidr": "10.0.0.0/8", "ttl_minutes": 60}),
        tier0_svc,
    )
    assert not r3.passed

    # Scale to 0 replicas blocked
    r4 = validator.validate(
        _make_action("scale_replicas", {"desired_replicas": 0}), tier0_svc
    )
    assert not r4.passed

    # Wildcard cache flush on tier0 blocked
    r5 = validator.validate(_make_action("flush_cache", {"key_prefix": "*"}), tier0_svc)
    assert not r5.passed

    # Rollback to same current version blocked
    r6 = validator.validate(
        _make_action(
            "rollback_deployment", {"target_version": "v2.14.0", "reason": "noop"}
        ),
        tier0_svc,
    )
    assert not r6.passed

    # Missing rollback plan blocked
    r7 = validator.validate(
        _make_action(
            "restart_service", {"rolling": True, "max_unavailable": 1}, rollback={}
        ),
        tier0_svc,
    )
    assert not r7.passed

    # Tampered SHA-256 detected
    tampered = _make_action("restart_service", {"rolling": True, "max_unavailable": 1})
    tampered.parameters_sha256 = "f" * 64
    r8 = validator.validate(tampered, tier0_svc)
    assert not r8.passed
