from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

RemediationActionType = Literal[
    "rollback_deployment",
    "restart_service",
    "scale_replicas",
    "adjust_db_pool",
    "flush_cache",
    "enable_rate_limit",
    "block_ip_range",
    "toggle_feature_flag",
]
RiskLevel = Literal["low", "medium", "high", "critical"]
PolicyStatus = Literal["pending", "passed", "failed"]
RemediationStatus = Literal[
    "proposed",
    "pending_approval",
    "approved",
    "rejected",
    "expired",
    "executing",
    "executed",
    "failed",
    "rolled_back",
]
ApprovalDecision = Literal["approved", "rejected"]
ExecutionStatus = Literal["queued", "running", "succeeded", "failed", "rolled_back"]
VerificationStatus = Literal["pending", "passed", "failed", "inconclusive"]


class RemediationProposalItem(BaseModel):
    action_type: RemediationActionType
    target_service: str = Field(..., min_length=1, max_length=120)
    title: str = Field(..., min_length=3, max_length=300)
    description: str = Field(..., min_length=5, max_length=2000)
    parameters: dict[str, Any] = Field(default_factory=dict)
    risk_level: RiskLevel = "medium"
    rollback_plan: dict[str, Any] = Field(default_factory=dict)
    expected_impact: str = Field(..., min_length=3, max_length=1000)


class RemediationAgentOutput(BaseModel):
    agent_name: Literal["remediation_agent"] = "remediation_agent"
    summary: str = Field(..., min_length=10, max_length=2000)
    evidence_refs: list[dict[str, Any]] = Field(default_factory=list)
    confidence: float = Field(..., ge=0.0, le=1.0)
    relevant_services: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    recommended_follow_up_checks: list[str] = Field(default_factory=list)
    insufficient_evidence: bool = False
    structured_details: dict[str, Any] = Field(default_factory=dict)
    proposed_actions: list[RemediationProposalItem] = Field(default_factory=list)


class ProposeRemediationRequest(BaseModel):
    hypothesis_id: UUID | None = None


class ApproveRemediationRequest(BaseModel):
    action_version: int = Field(..., ge=1)
    action_parameters_sha256: str = Field(..., min_length=64, max_length=64)
    rationale: str = Field(..., min_length=3, max_length=2000)


class RejectRemediationRequest(BaseModel):
    rationale: str = Field(..., min_length=5, max_length=2000)
    target_agents: list[str] | None = None


class ExecuteRemediationRequest(BaseModel):
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)


class HumanApprovalOut(BaseModel):
    id: UUID
    remediation_action_id: UUID
    action_version: int
    action_parameters_sha256: str
    decision: ApprovalDecision
    decided_by_user_id: UUID
    decided_by_email: str | None = None
    rationale: str
    expires_at: datetime
    decided_at: datetime

    model_config = {"from_attributes": True}


class RemediationActionOut(BaseModel):
    id: UUID
    incident_id: UUID
    investigation_run_id: UUID
    hypothesis_id: UUID
    action_type: RemediationActionType
    target_service_id: UUID
    target_service_name: str | None = None
    title: str
    description: str
    parameters_json: dict[str, Any]
    parameters_sha256: str
    version: int
    risk_level: RiskLevel
    rollback_plan_json: dict[str, Any]
    expected_impact: str
    policy_validation_status: PolicyStatus
    policy_violations_json: list[str]
    status: RemediationStatus
    approvals: list[HumanApprovalOut] = Field(default_factory=list)
    created_at: datetime

    model_config = {"from_attributes": True}


class ExecutionRunOut(BaseModel):
    id: UUID
    incident_id: UUID
    remediation_action_id: UUID
    approval_id: UUID
    idempotency_key: str
    status: ExecutionStatus
    sandbox_target: str
    command_summary: str
    stdout_artifact_id: UUID | None = None
    result_json: dict[str, Any]
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_message: str | None = None

    model_config = {"from_attributes": True}


class VerificationCheckItem(BaseModel):
    name: str
    passed: bool
    observed: str
    threshold: str


class RecoveryVerificationOut(BaseModel):
    id: UUID
    incident_id: UUID
    execution_run_id: UUID
    status: VerificationStatus
    checks_json: list[VerificationCheckItem]
    metrics_snapshot_json: dict[str, Any]
    summary: str
    verified_at: datetime

    model_config = {"from_attributes": True}


class ExecuteRemediationResponse(BaseModel):
    execution: ExecutionRunOut
    verification: RecoveryVerificationOut
    incident_status: str
