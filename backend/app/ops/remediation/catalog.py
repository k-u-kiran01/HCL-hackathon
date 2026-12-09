from __future__ import annotations

import hashlib
import ipaddress
import json
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ActionCatalogSpec:
    action_type: str
    default_risk: str
    required_keys: tuple[str, ...]
    description: str


ALLOWLISTED_ACTIONS: dict[str, ActionCatalogSpec] = {
    "rollback_deployment": ActionCatalogSpec(
        action_type="rollback_deployment",
        default_risk="medium",
        required_keys=("target_version", "reason"),
        description="Rollback service deployment to a known good version.",
    ),
    "restart_service": ActionCatalogSpec(
        action_type="restart_service",
        default_risk="low",
        required_keys=("rolling", "max_unavailable"),
        description="Perform a controlled rolling restart of service instances.",
    ),
    "scale_replicas": ActionCatalogSpec(
        action_type="scale_replicas",
        default_risk="low",
        required_keys=("desired_replicas",),
        description="Scale service replica count within safe bounds (1..20).",
    ),
    "adjust_db_pool": ActionCatalogSpec(
        action_type="adjust_db_pool",
        default_risk="medium",
        required_keys=("max_pool_size", "pool_timeout_sec"),
        description="Adjust database connection pool size and acquisition timeout.",
    ),
    "flush_cache": ActionCatalogSpec(
        action_type="flush_cache",
        default_risk="medium",
        required_keys=("key_prefix",),
        description="Invalidate cache keys matching a scoped prefix.",
    ),
    "enable_rate_limit": ActionCatalogSpec(
        action_type="enable_rate_limit",
        default_risk="low",
        required_keys=("requests_per_minute", "endpoint"),
        description="Enable protective rate limiting on an endpoint.",
    ),
    "block_ip_range": ActionCatalogSpec(
        action_type="block_ip_range",
        default_risk="high",
        required_keys=("cidr", "ttl_minutes"),
        description="Block an abusive IPv4 CIDR range at the WAF/edge.",
    ),
    "toggle_feature_flag": ActionCatalogSpec(
        action_type="toggle_feature_flag",
        default_risk="low",
        required_keys=("flag_name", "enabled"),
        description="Toggle an operational circuit-breaker or feature flag.",
    ),
}


def compute_parameters_sha256(parameters: dict[str, Any]) -> str:
    canonical = json.dumps(parameters or {}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def is_valid_strict_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def validate_ipv4_cidr(cidr: Any) -> str | None:
    if not isinstance(cidr, str) or not cidr.strip():
        return "block_ip_range 'cidr' must be a non-empty IPv4 CIDR string."
    try:
        network = ipaddress.IPv4Network(cidr.strip(), strict=False)
    except ValueError:
        return f"Invalid IPv4 CIDR '{cidr}'."
    if str(network) == "0.0.0.0/0" or network.prefixlen == 0:
        return "Blocking 0.0.0.0/0 is strictly forbidden."
    if network.prefixlen < 16:
        return f"CIDR prefix /{network.prefixlen} is too broad; minimum allowed prefix is /16."
    return None
