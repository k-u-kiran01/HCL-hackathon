from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from app.ops.remediation.catalog import (
    ALLOWLISTED_ACTIONS,
    compute_parameters_sha256,
    is_valid_strict_int,
    validate_ipv4_cidr,
)


@dataclass
class PolicyResult:
    passed: bool
    status: Literal["passed", "failed"]
    violations: list[str] = field(default_factory=list)


class PolicyValidator:
    """Deterministic policy & guardrail validator for allowlisted remediation actions."""

    def validate(self, action: Any, target_service: Any) -> PolicyResult:
        violations: list[str] = []
        action_type = str(getattr(action, "action_type", ""))
        params: dict[str, Any] = dict(getattr(action, "parameters_json", {}) or {})
        rollback_plan: dict[str, Any] = dict(
            getattr(action, "rollback_plan_json", {}) or {}
        )
        stored_sha = getattr(action, "parameters_sha256", "")

        spec = ALLOWLISTED_ACTIONS.get(action_type)
        if spec is None:
            violations.append(
                f"Action type '{action_type}' is not in the allowlisted remediation catalog."
            )
            return PolicyResult(passed=False, status="failed", violations=violations)

        if not rollback_plan:
            violations.append("A non-empty structured rollback_plan_json is required.")

        expected_sha = compute_parameters_sha256(params)
        if stored_sha != expected_sha:
            violations.append(
                "parameters_sha256 mismatch: stored hash does not match parameters_json."
            )

        for key in spec.required_keys:
            if key not in params:
                violations.append(
                    f"Missing required parameter '{key}' for '{action_type}'."
                )

        if violations:
            return PolicyResult(passed=False, status="failed", violations=violations)

        service_tier = str(getattr(target_service, "tier", "tier1"))
        current_version = str(getattr(target_service, "current_version", ""))

        if action_type == "rollback_deployment":
            target_version = params.get("target_version")
            reason = params.get("reason")
            if not isinstance(target_version, str) or not target_version.strip():
                violations.append(
                    "rollback_deployment 'target_version' must be a non-empty string."
                )
            elif target_version.strip() == current_version:
                violations.append(
                    f"rollback_deployment 'target_version' ({target_version}) must differ "
                    f"from current_version ({current_version})."
                )
            if not isinstance(reason, str) or not reason.strip():
                violations.append(
                    "rollback_deployment 'reason' must be a non-empty string."
                )

        elif action_type == "restart_service":
            rolling = params.get("rolling")
            max_unavail = params.get("max_unavailable")
            if not isinstance(rolling, bool):
                violations.append("restart_service 'rolling' must be a boolean.")
            if not is_valid_strict_int(max_unavail) or not (1 <= max_unavail <= 2):
                violations.append(
                    "restart_service 'max_unavailable' must be an integer between 1 and 2."
                )

        elif action_type == "scale_replicas":
            desired = params.get("desired_replicas")
            if (
                not is_valid_strict_int(desired)
                or desired == 0
                or not (1 <= desired <= 20)
            ):
                violations.append(
                    "scale_replicas 'desired_replicas' must be an integer between 1 and 20 (never 0)."
                )

        elif action_type == "adjust_db_pool":
            pool_size = params.get("max_pool_size")
            timeout = params.get("pool_timeout_sec")
            if not is_valid_strict_int(pool_size) or not (20 <= pool_size <= 200):
                violations.append(
                    "adjust_db_pool 'max_pool_size' must be an integer between 20 and 200."
                )
            if not is_valid_strict_int(timeout) or not (5 <= timeout <= 60):
                violations.append(
                    "adjust_db_pool 'pool_timeout_sec' must be an integer between 5 and 60."
                )

        elif action_type == "flush_cache":
            prefix = params.get("key_prefix")
            if not isinstance(prefix, str) or not prefix.strip():
                violations.append(
                    "flush_cache 'key_prefix' must be a non-empty string."
                )
            elif service_tier == "tier0" and prefix.strip() == "*":
                violations.append(
                    "flush_cache '*' wildcard flush is forbidden on tier0 services."
                )

        elif action_type == "enable_rate_limit":
            rpm = params.get("requests_per_minute")
            endpoint = params.get("endpoint")
            if not is_valid_strict_int(rpm) or not (10 <= rpm <= 10000):
                violations.append(
                    "enable_rate_limit 'requests_per_minute' must be an integer between 10 and 10000."
                )
            if not isinstance(endpoint, str) or not endpoint.strip():
                violations.append(
                    "enable_rate_limit 'endpoint' must be a non-empty string."
                )

        elif action_type == "block_ip_range":
            cidr_err = validate_ipv4_cidr(params.get("cidr"))
            if cidr_err:
                violations.append(cidr_err)
            ttl = params.get("ttl_minutes")
            if not is_valid_strict_int(ttl) or not (5 <= ttl <= 1440):
                violations.append(
                    "block_ip_range 'ttl_minutes' must be an integer between 5 and 1440."
                )

        elif action_type == "toggle_feature_flag":
            flag_name = params.get("flag_name")
            enabled = params.get("enabled")
            if not isinstance(flag_name, str) or not flag_name.strip():
                violations.append(
                    "toggle_feature_flag 'flag_name' must be a non-empty string."
                )
            if not isinstance(enabled, bool):
                violations.append("toggle_feature_flag 'enabled' must be a boolean.")

        passed = len(violations) == 0
        return PolicyResult(
            passed=passed,
            status="passed" if passed else "failed",
            violations=violations,
        )
