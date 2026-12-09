from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class InvestigationState(TypedDict):
    # Identifiers
    incident_id: str
    investigation_run_id: str
    run_number: int
    trigger_reason: str                       # initial | rejection_feedback | failed_recovery | manual
    feedback_text: str | None
    target_agents: list[str]                  # Subset of 4 specialists for targeted reinvestigation

    # Input Context (read-only once loaded)
    incident_context: dict[str, Any]
    correlated_events: list[dict[str, Any]]
    valid_source_ref_ids: set[str]            # Ground-truth IDs for anti-hallucination validator
    service_topology: dict[str, Any]
    prior_hypotheses: list[dict[str, Any]]

    # Parallel Fan-In Reducers (operator.add merges parallel branch outputs safely)
    agent_outputs: Annotated[list[dict[str, Any]], operator.add]
    agent_errors: Annotated[list[dict[str, Any]], operator.add]

    # Aggregated & Validated Outputs
    validated_evidence: list[dict[str, Any]]
    rejected_evidence_count: int
    contradictions: list[dict[str, Any]]
    ranked_hypotheses: list[dict[str, Any]]
    insufficient_evidence: bool

    # Control & Telemetry
    retry_counts: dict[str, int]
    status: str                               # running | completed | failed
