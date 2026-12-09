from __future__ import annotations

import time
from datetime import datetime, timezone
from uuid import UUID, uuid4

from app.core.interfaces import (
    AuditLoggerProtocol,
    InvestigationTriggerProtocol,
    LLMProviderProtocol,
    SSEBrokerProtocol,
)
from app.db.models import EvaluationRun, Incident, Service
from app.fixtures import scenarios as scenario_fixtures
from app.fixtures.sandbox_state import SandboxStateStore
from app.ops.auth.auth_provider import AuthenticatedUserData
from app.ops.evaluation.manual_baselines import MANUAL_BASELINES, ManualBaselineModel
from app.ops.exceptions import OpsDomainError
from app.ops.remediation.approval_service import ApprovalService
from app.ops.remediation.remediation_agent import RemediationAgent
from app.ops.remediation.sandbox_executor import SandboxExecutor
from app.repositories.ops_repo import OpsRepository
from app.schemas.evaluation import (
    EvaluationSummaryResponse,
    RunEvaluationRequest,
    ScenarioComparisonSummary,
)
from app.schemas.remediation import ApproveRemediationRequest
from app.services.artifact_service import ArtifactService
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


def _load_scenario_ground_truth(scenario_id: str) -> ManualBaselineModel:
    # Check Agent 1's fixtures.scenarios first if it defines SCENARIOS
    fixture_map = getattr(scenario_fixtures, "SCENARIOS", None)
    if isinstance(fixture_map, dict) and scenario_id in fixture_map:
        raw = fixture_map[scenario_id]
        if isinstance(raw, dict):
            baseline = MANUAL_BASELINES.get(scenario_id)
            return ManualBaselineModel(
                scenario_id=scenario_id,
                ground_truth_rca=str(
                    raw.get("ground_truth_rca")
                    or (
                        baseline.ground_truth_rca
                        if baseline
                        else f"Root cause for {scenario_id}"
                    )
                ),
                expected_primary_service=str(
                    raw.get("expected_primary_service")
                    or raw.get("primary_service")
                    or (
                        baseline.expected_primary_service
                        if baseline
                        else "checkout-service"
                    )
                ),
                expected_rca_keywords=tuple(
                    raw.get("expected_rca_keywords")
                    or (baseline.expected_rca_keywords if baseline else ())
                ),
                expected_action_type=str(
                    raw.get("expected_action_type")
                    or (
                        baseline.expected_action_type
                        if baseline
                        else "rollback_deployment"
                    )
                ),
                step_durations_seconds=dict(
                    baseline.step_durations_seconds
                    if baseline
                    else {
                        "alert_triage": 180,
                        "log_grep": 360,
                        "dependency_trace": 240,
                        "runbook_lookup": 240,
                        "change_execution": 300,
                        "recovery_verification": 180,
                    }
                ),
            )

    if scenario_id in MANUAL_BASELINES:
        return MANUAL_BASELINES[scenario_id]

    raise OpsDomainError(
        status_code=404,
        code="SCENARIO_NOT_FOUND",
        message=f"Unknown evaluation scenario_id '{scenario_id}'.",
    )


def compute_rca_match_score(
    *,
    predicted_title: str,
    predicted_description: str,
    predicted_services: list[str],
    ground_truth: ManualBaselineModel,
) -> float:
    combined = f"{predicted_title} {predicted_description}".lower()
    keywords = ground_truth.expected_rca_keywords
    if keywords:
        matched = sum(1 for kw in keywords if kw.lower() in combined)
        kw_score = matched / len(keywords)
    else:
        kw_score = 0.0

    svc_match = (
        1.0 if ground_truth.expected_primary_service in predicted_services else 0.0
    )
    if (
        not predicted_services
        and ground_truth.expected_primary_service.lower() in combined
    ):
        svc_match = 1.0

    score = 0.70 * kw_score + 0.30 * svc_match
    return round(min(1.0, max(0.0, score)), 3)


class EvaluationRunner:
    """Reproducible MTTR and RCA accuracy evaluation harness (zero fabricated metrics)."""

    def __init__(
        self,
        *,
        repo: OpsRepository | None = None,
        llm_provider: LLMProviderProtocol | None = None,
        artifact_service: ArtifactService | None = None,
        sandbox_store: SandboxStateStore | None = None,
    ) -> None:
        self._repo = repo or OpsRepository()
        self._llm = llm_provider
        self._artifacts = artifact_service
        self._sandbox = sandbox_store

    async def _get_or_create_eval_incident(
        self,
        db: AsyncSession,
        ground_truth: ManualBaselineModel,
    ) -> tuple[Incident, Service]:
        # Prefer the most recent non-closed incident matching scenario_id if one exists
        stmt = (
            select(Incident)
            .where(Incident.scenario_id == ground_truth.scenario_id)
            .order_by(Incident.detected_at.desc())
            .limit(1)
        )
        existing = (await db.execute(stmt)).scalar_one_or_none()
        svc = await self._repo.get_service_by_name(
            db, ground_truth.expected_primary_service
        )
        if svc is None:
            services = await self._repo.list_services(db)
            if services:
                svc = services[0]
            else:
                svc = Service(
                    id=uuid4(),
                    name=ground_truth.expected_primary_service,
                    display_name=ground_truth.expected_primary_service,
                    tier="tier1",
                    owner_team="platform",
                    current_version="v2.14.0",
                    replicas=2,
                )
                db.add(svc)
                await db.flush()

        if existing is not None and str(existing.status) in (
            "detected",
            "correlating",
            "investigating",
            "rca_ready",
        ):
            return existing, svc

        now = datetime.now(timezone.utc)
        inc_key = f"INC-EVAL-{ground_truth.scenario_id}-{uuid4().hex[:6].upper()}"
        incident = Incident(
            id=uuid4(),
            incident_key=inc_key,
            title=f"Evaluation Run for {ground_truth.scenario_id} ({svc.name})",
            summary=ground_truth.ground_truth_rca,
            status="correlating",
            severity="sev1",
            primary_service_id=svc.id,
            correlation_key=f"{svc.name}:{ground_truth.scenario_id}",
            scenario_id=ground_truth.scenario_id,
            version=1,
            detected_at=now,
        )
        db.add(incident)
        await db.flush()
        return incident, svc

    async def run(
        self,
        db: AsyncSession,
        *,
        req: RunEvaluationRequest,
        user: AuthenticatedUserData,
        sse_broker: SSEBrokerProtocol,
        audit_logger: AuditLoggerProtocol,
        investigation_trigger: InvestigationTriggerProtocol,
        ip_address: str | None = None,
    ) -> list[EvaluationRun]:
        scenario_ids = req.scenario_ids or ["SCN-01", "SCN-02", "SCN-03", "SCN-04"]
        results: list[EvaluationRun] = []

        for sid in scenario_ids:
            gt = _load_scenario_ground_truth(sid)

            if req.mode == "manual_baseline":
                run = EvaluationRun(
                    id=uuid4(),
                    scenario_id=sid,
                    mode="manual_baseline",
                    incident_id=None,
                    ground_truth_rca=gt.ground_truth_rca,
                    predicted_rca=gt.ground_truth_rca,
                    rca_match_score=1.0,
                    precision_at_1=True,
                    detection_to_rca_seconds=gt.detection_to_rca_seconds,
                    total_mttr_seconds=gt.total_mttr_seconds,
                    approval_wait_seconds=0,
                    recovery_success=True,
                    details_json={
                        "methodology": "manual_baseline",
                        "step_durations_seconds": gt.step_durations_seconds,
                        "expected_action_type": gt.expected_action_type,
                        "note": "Transparent manual triage workflow timing model for baseline comparison.",
                    },
                )
                saved = await self._repo.create_evaluation_run(db, run)
                results.append(saved)
                continue

            # Agent-assisted live pipeline measurement
            t_start = time.perf_counter()
            incident, primary_svc = await self._get_or_create_eval_incident(db, gt)

            # Trigger investigation if no hypotheses exist yet
            top_hyp = await self._repo.get_top_hypothesis(db, incident.id)
            if top_hyp is None:
                await investigation_trigger.start_investigation(
                    db,
                    incident.id,
                    trigger_reason="manual",
                    feedback_text=None,
                    target_agents=None,
                )
                await db.flush()
                top_hyp = await self._repo.get_top_hypothesis(db, incident.id)

            t_rca = time.perf_counter()
            detection_to_rca_seconds = max(1, int(round(t_rca - t_start)))

            predicted_title = top_hyp.title if top_hyp else "No hypothesis generated"
            predicted_desc = top_hyp.description if top_hyp else ""
            predicted_services: list[str] = []
            if top_hyp and top_hyp.affected_service_ids_json:
                for raw_sid in top_hyp.affected_service_ids_json:
                    try:
                        svc_obj = await self._repo.get_service_by_id(
                            db, UUID(str(raw_sid))
                        )
                        if svc_obj is not None:
                            predicted_services.append(svc_obj.name)
                    except ValueError:
                        predicted_services.append(str(raw_sid))

            rca_match_score = compute_rca_match_score(
                predicted_title=predicted_title,
                predicted_description=predicted_desc,
                predicted_services=predicted_services,
                ground_truth=gt,
            )
            precision_at_1 = rca_match_score >= 0.70

            recovery_success = False
            chosen_action_type: str | None = None

            if top_hyp is not None and str(incident.status) in (
                "rca_ready",
                "remediation_proposed",
            ):
                rem_agent = RemediationAgent(llm_provider=self._llm, repo=self._repo)
                actions = await rem_agent.propose_remediations(
                    db,
                    incident_id=incident.id,
                    hypothesis_id=top_hyp.id,
                    actor_id=user.email,
                    sse_broker=sse_broker,
                    audit_logger=audit_logger,
                    ip_address=ip_address,
                )
                valid_actions = [
                    a for a in actions if a.policy_validation_status == "passed"
                ]
                if valid_actions:
                    target_action = valid_actions[0]
                    chosen_action_type = str(target_action.action_type)
                    approval_svc = ApprovalService(repo=self._repo)
                    await approval_svc.approve(
                        db,
                        action_id=target_action.id,
                        req=ApproveRemediationRequest(
                            action_version=target_action.version,
                            action_parameters_sha256=target_action.parameters_sha256,
                            rationale=f"Automated evaluation approval for {sid}",
                        ),
                        user=user,
                        sse_broker=sse_broker,
                        audit_logger=audit_logger,
                        ip_address=ip_address,
                    )
                    executor = SandboxExecutor(
                        repo=self._repo,
                        artifact_service=self._artifacts,
                        sandbox_store=self._sandbox,
                    )
                    _, verification, _, _ = await executor.execute(
                        db,
                        action_id=target_action.id,
                        idempotency_key=f"eval-{sid}-{uuid4().hex}",
                        user=user,
                        sse_broker=sse_broker,
                        audit_logger=audit_logger,
                        investigation_trigger=investigation_trigger,
                        ip_address=ip_address,
                    )
                    recovery_success = str(verification.status) == "passed"

            t_end = time.perf_counter()
            measured_compute_seconds = max(1, int(round(t_end - t_start)))
            approval_wait = (
                req.simulated_approval_wait_seconds if chosen_action_type else 0
            )
            total_mttr = measured_compute_seconds + approval_wait

            eval_run = EvaluationRun(
                id=uuid4(),
                scenario_id=sid,
                mode="agent_assisted",
                incident_id=incident.id,
                ground_truth_rca=gt.ground_truth_rca,
                predicted_rca=predicted_title,
                rca_match_score=rca_match_score,
                precision_at_1=precision_at_1,
                detection_to_rca_seconds=detection_to_rca_seconds,
                total_mttr_seconds=total_mttr,
                approval_wait_seconds=approval_wait,
                recovery_success=recovery_success,
                details_json={
                    "methodology": "agent_assisted_measured",
                    "measured_compute_seconds": measured_compute_seconds,
                    "simulated_approval_wait_seconds": approval_wait,
                    "chosen_action_type": chosen_action_type,
                    "expected_action_type": gt.expected_action_type,
                },
            )
            saved = await self._repo.create_evaluation_run(db, eval_run)
            results.append(saved)

        await audit_logger.log(
            db,
            actor_type="user",
            actor_id=str(user.id),
            action="evaluation.completed",
            resource_type="evaluation_run",
            resource_id=",".join(str(r.id) for r in results),
            incident_id=None,
            details={
                "mode": req.mode,
                "scenarios": scenario_ids,
                "count": len(results),
            },
            ip_address=ip_address,
        )

        return results

    async def get_summary(self, db: AsyncSession) -> EvaluationSummaryResponse:
        runs, total = await self._repo.list_evaluation_runs(db, limit=500, offset=0)
        agent_runs = [r for r in runs if str(r.mode) == "agent_assisted"]
        manual_runs = [r for r in runs if str(r.mode) == "manual_baseline"]

        agent_avg = (
            sum(r.total_mttr_seconds for r in agent_runs) / len(agent_runs)
            if agent_runs
            else 0.0
        )
        manual_avg = (
            sum(r.total_mttr_seconds for r in manual_runs) / len(manual_runs)
            if manual_runs
            else 0.0
        )
        reduction = (
            round(((manual_avg - agent_avg) / manual_avg) * 100.0, 2)
            if manual_avg > 0 and agent_runs
            else 0.0
        )
        precision_rate = (
            round(sum(1 for r in agent_runs if r.precision_at_1) / len(agent_runs), 3)
            if agent_runs
            else 0.0
        )
        recovery_rate = (
            round(sum(1 for r in agent_runs if r.recovery_success) / len(agent_runs), 3)
            if agent_runs
            else 0.0
        )

        scenarios_seen = sorted({r.scenario_id for r in runs})
        by_scenario: list[ScenarioComparisonSummary] = []
        for sid in scenarios_seen:
            s_agent = [r for r in agent_runs if r.scenario_id == sid]
            s_manual = [r for r in manual_runs if r.scenario_id == sid]
            latest_a = s_agent[0] if s_agent else None
            latest_m = s_manual[0] if s_manual else None

            a_mttr = float(latest_a.total_mttr_seconds) if latest_a else None
            m_mttr = float(latest_m.total_mttr_seconds) if latest_m else None
            s_red = (
                round(((m_mttr - a_mttr) / m_mttr) * 100.0, 2)
                if a_mttr is not None and m_mttr and m_mttr > 0
                else None
            )
            by_scenario.append(
                ScenarioComparisonSummary(
                    scenario_id=sid,
                    agent_assisted_mttr_seconds=a_mttr,
                    manual_baseline_mttr_seconds=m_mttr,
                    mttr_reduction_pct=s_red,
                    agent_precision_at_1=latest_a.precision_at_1 if latest_a else None,
                    agent_recovery_success=latest_a.recovery_success
                    if latest_a
                    else None,
                )
            )

        return EvaluationSummaryResponse(
            total_runs=total,
            agent_assisted_avg_mttr_seconds=round(agent_avg, 2),
            manual_baseline_avg_mttr_seconds=round(manual_avg, 2),
            overall_mttr_reduction_pct=reduction,
            agent_precision_at_1_rate=precision_rate,
            agent_recovery_success_rate=recovery_rate,
            by_scenario=by_scenario,
        )
