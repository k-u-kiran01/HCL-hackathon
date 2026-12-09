from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

EvaluationMode = Literal["agent_assisted", "manual_baseline"]


class RunEvaluationRequest(BaseModel):
    scenario_ids: list[str] | None = None
    mode: EvaluationMode = "agent_assisted"
    simulated_approval_wait_seconds: int = Field(default=15, ge=0, le=3600)


class EvaluationRunOut(BaseModel):
    id: UUID
    scenario_id: str
    mode: EvaluationMode
    incident_id: UUID | None = None
    ground_truth_rca: str
    predicted_rca: str
    rca_match_score: float
    precision_at_1: bool
    detection_to_rca_seconds: int
    total_mttr_seconds: int
    approval_wait_seconds: int
    recovery_success: bool
    details_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime

    model_config = {"from_attributes": True}


class ScenarioComparisonSummary(BaseModel):
    scenario_id: str
    agent_assisted_mttr_seconds: float | None = None
    manual_baseline_mttr_seconds: float | None = None
    mttr_reduction_pct: float | None = None
    agent_precision_at_1: bool | None = None
    agent_recovery_success: bool | None = None


class EvaluationSummaryResponse(BaseModel):
    total_runs: int
    agent_assisted_avg_mttr_seconds: float
    manual_baseline_avg_mttr_seconds: float
    overall_mttr_reduction_pct: float
    agent_precision_at_1_rate: float
    agent_recovery_success_rate: float
    by_scenario: list[ScenarioComparisonSummary]
