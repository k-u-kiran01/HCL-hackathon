from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from app.core.interfaces import (
    AuditLoggerProtocol,
    InvestigationTriggerProtocol,
    SSEBrokerProtocol,
)
from app.db.models import (
    ExecutionRun,
    Incident,
    RecoveryVerification,
    RemediationAction,
    Service,
)
from app.fixtures.sandbox_state import SandboxStateStore
from app.ops.auth.auth_provider import AuthenticatedUserData
from app.ops.exceptions import OpsDomainError
from app.ops.remediation.catalog import compute_parameters_sha256
from app.ops.remediation.policy_validator import PolicyValidator
from app.ops.remediation.recovery_verifier import RecoveryVerifier
from app.repositories.ops_repo import OpsRepository
from app.services.artifact_service import ArtifactService
from app.services.state_machine import IncidentStateMachine
from sqlalchemy.ext.asyncio import AsyncSession


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _apply_sandbox_mutation(
    store: Any,
    *,
    action: RemediationAction,
    target_service: Service,
    incident: Incident,
) -> tuple[str, dict[str, Any]]:
    """Apply deterministic mutation to SandboxStateStore and return (stdout_log, result_json)."""
    action_type = str(action.action_type)
    params = dict(action.parameters_json or {})
    svc_name = target_service.name
    scenario_id = incident.scenario_id or ""

    if hasattr(store, "apply_remediation"):
        result = store.apply_remediation(
            service_name=svc_name,
            action_type=action_type,
            parameters=params,
            scenario_id=scenario_id,
        )
        if isinstance(result, dict):
            stdout = result.get(
                "stdout",
                f"[sandbox] Executed {action_type} on {svc_name} with {params}\nStatus: OK",
            )
            return str(stdout), result

    # Fallback direct mutation on dict-backed SandboxStateStore
    services_map: dict[str, dict[str, Any]] | None = None
    if hasattr(store, "get_state") and callable(store.get_state):
        state = store.get_state()
        if isinstance(state, dict):
            services_map = state.setdefault("services", {})
    elif hasattr(store, "services") and isinstance(store.services, dict):
        services_map = store.services

    svc_state = (
        services_map.setdefault(svc_name, {}) if services_map is not None else {}
    )

    # Determine whether this action actually resolves the active incident scenario
    effective = False
    if scenario_id in ("SCN-01", "SCN-01-R") and action_type in (
        "rollback_deployment",
        "adjust_db_pool",
    ):
        effective = True
    elif scenario_id == "SCN-02" and action_type in (
        "toggle_feature_flag",
        "scale_replicas",
        "restart_service",
    ):
        effective = True
    elif scenario_id == "SCN-03" and action_type in (
        "rollback_deployment",
        "restart_service",
    ):
        effective = True
    elif scenario_id == "SCN-04" and action_type in (
        "block_ip_range",
        "enable_rate_limit",
    ):
        effective = True
    elif not scenario_id:
        effective = True

    if action_type == "rollback_deployment":
        new_ver = str(params["target_version"])
        target_service.current_version = new_ver
        svc_state["version"] = new_ver
        if effective:
            svc_state.update(
                {
                    "db_pool_active": 11,
                    "db_pool_max": 50,
                    "error_rate_pct": 0.2,
                    "latency_p95_ms": 95.0,
                    "resource_saturation_pct": 22.0,
                    "oom_kills": 0,
                }
            )
    elif action_type == "adjust_db_pool":
        svc_state["db_pool_max"] = params["max_pool_size"]
        if effective:
            svc_state.update(
                {
                    "db_pool_active": 18,
                    "error_rate_pct": 0.4,
                    "latency_p95_ms": 140.0,
                    "resource_saturation_pct": 35.0,
                }
            )
    elif action_type == "scale_replicas":
        new_replicas = int(params["desired_replicas"])
        target_service.replicas = new_replicas
        svc_state["replicas"] = new_replicas
        if effective:
            svc_state.update(
                {
                    "error_rate_pct": 0.3,
                    "latency_p95_ms": 160.0,
                    "resource_saturation_pct": 42.0,
                }
            )
    elif action_type == "restart_service":
        svc_state["restarted_at"] = datetime.now(timezone.utc).isoformat()
        if effective:
            svc_state.update(
                {
                    "error_rate_pct": 0.2,
                    "latency_p95_ms": 130.0,
                    "resource_saturation_pct": 38.0,
                    "oom_kills": 0,
                }
            )
    elif action_type == "toggle_feature_flag":
        flags = svc_state.setdefault("feature_flags", {})
        flags[str(params["flag_name"])] = bool(params["enabled"])
        if effective:
            svc_state.update(
                {
                    "error_rate_pct": 0.15,
                    "latency_p95_ms": 145.0,
                    "resource_saturation_pct": 30.0,
                }
            )
    elif action_type == "block_ip_range":
        deny_list = svc_state.setdefault("waf_deny_cidrs", [])
        if params["cidr"] not in deny_list:
            deny_list.append(params["cidr"])
        if effective:
            svc_state.update(
                {
                    "error_rate_pct": 0.4,
                    "latency_p95_ms": 110.0,
                    "resource_saturation_pct": 28.0,
                }
            )
    elif action_type == "enable_rate_limit":
        svc_state["rate_limit"] = params
        if effective:
            svc_state.update(
                {
                    "error_rate_pct": 0.5,
                    "latency_p95_ms": 135.0,
                    "resource_saturation_pct": 34.0,
                }
            )
    elif action_type == "flush_cache":
        svc_state["last_flushed_prefix"] = params["key_prefix"]
        if effective:
            svc_state.update(
                {
                    "error_rate_pct": 0.3,
                    "latency_p95_ms": 125.0,
                    "resource_saturation_pct": 32.0,
                }
            )

    if hasattr(store, "save") and callable(store.save):
        store.save()

    stdout = (
        f"[sandbox-executor] target={svc_name} action={action_type}\n"
        f"[sandbox-executor] parameters={params}\n"
        f"[sandbox-executor] effective_for_scenario={effective}\n"
        f"[sandbox-executor] post_state={svc_state}\n"
    )
    return stdout, {
        "service": svc_name,
        "action_type": action_type,
        "effective": effective,
        "post_state": svc_state,
    }


class SandboxExecutor:
    """Executes policy-validated, human-approved remediations idempotently in sandbox."""

    def __init__(
        self,
        *,
        repo: OpsRepository | None = None,
        policy_validator: PolicyValidator | None = None,
        artifact_service: ArtifactService | None = None,
        sandbox_store: SandboxStateStore | None = None,
        recovery_verifier: RecoveryVerifier | None = None,
    ) -> None:
        self._repo = repo or OpsRepository()
        self._validator = policy_validator or PolicyValidator()
        self._artifacts = artifact_service
        self._sandbox = sandbox_store
        self._verifier = recovery_verifier

    async def execute(
        self,
        db: AsyncSession,
        *,
        action_id: UUID,
        idempotency_key: str,
        user: AuthenticatedUserData,
        sse_broker: SSEBrokerProtocol,
        audit_logger: AuditLoggerProtocol,
        investigation_trigger: InvestigationTriggerProtocol,
        ip_address: str | None = None,
    ) -> tuple[ExecutionRun, RecoveryVerification, Incident, bool]:
        """Execute approved action after enforcing all 6 strict security gates.

        Returns (execution_run, recovery_verification, incident, was_idempotent_replay).
        """
        existing_exec = await self._repo.get_execution_by_idempotency_key(
            db, idempotency_key
        )
        if existing_exec is not None:
            if existing_exec.remediation_action_id != action_id:
                raise OpsDomainError(
                    status_code=409,
                    code="IDEMPOTENCY_KEY_CONFLICT",
                    message="Idempotency key already used for a different remediation action.",
                )
            existing_incident = await self._repo.get_incident(
                db, existing_exec.incident_id
            )
            existing_verif = await self._repo.get_verification_for_execution(
                db, existing_exec.id
            )
            if existing_incident is None or existing_verif is None:
                raise OpsDomainError(
                    status_code=409,
                    code="EXECUTION_INCOMPLETE",
                    message="Idempotent execution record is missing linked incident or verification.",
                )
            return existing_exec, existing_verif, existing_incident, True

        action = await self._repo.get_remediation_action(db, action_id)
        if action is None:
            raise OpsDomainError(
                status_code=404,
                code="REMEDIATION_NOT_FOUND",
                message=f"Remediation action {action_id} not found.",
            )

        incident = await self._repo.get_incident(db, action.incident_id)
        if incident is None:
            raise OpsDomainError(
                status_code=404,
                code="INCIDENT_NOT_FOUND",
                message=f"Incident {action.incident_id} not found.",
            )

        target_service = await self._repo.get_service_by_id(
            db, action.target_service_id
        )
        if target_service is None:
            raise OpsDomainError(
                status_code=404,
                code="SERVICE_NOT_FOUND",
                message=f"Target service {action.target_service_id} not found.",
            )

        # Gate 1: Action and incident must both be in approved state
        if str(action.status) != "approved" or str(incident.status) != "approved":
            raise OpsDomainError(
                status_code=409,
                code="APPROVAL_REQUIRED",
                message=(
                    f"Execution blocked: action status is '{action.status}' and "
                    f"incident status is '{incident.status}'. Both must be 'approved'."
                ),
                details={
                    "action_status": str(action.status),
                    "incident_status": str(incident.status),
                },
            )

        # Gate 2: Latest HumanApproval must exist and be 'approved'
        approval = await self._repo.get_latest_approval(db, action.id)
        if approval is None or str(approval.decision) != "approved":
            raise OpsDomainError(
                status_code=409,
                code="APPROVAL_REQUIRED",
                message="Execution blocked: no active human approval record found.",
            )

        # Gate 3: Version & canonical SHA-256 must match exactly
        canonical_sha = compute_parameters_sha256(action.parameters_json)
        if (
            approval.action_version != action.version
            or approval.action_parameters_sha256 != action.parameters_sha256
            or canonical_sha != action.parameters_sha256
        ):
            raise OpsDomainError(
                status_code=409,
                code="STALE_APPROVAL_MISMATCH",
                message="Execution blocked: approval binding does not match current action version/parameters.",
            )

        # Gate 4: Approval must not be expired
        now = datetime.now(timezone.utc)
        if _ensure_utc(approval.expires_at) <= now:
            action.status = "expired"
            action.updated_at = now
            await db.flush()
            await audit_logger.log(
                db,
                actor_type="system",
                actor_id="sandbox_executor",
                action="remediation.approval_expired",
                resource_type="remediation_action",
                resource_id=str(action.id),
                incident_id=incident.id,
                details={"approval_id": str(approval.id)},
                ip_address=ip_address,
            )
            await db.commit()
            raise OpsDomainError(
                status_code=409,
                code="APPROVAL_EXPIRED",
                message="Execution blocked: human approval has expired.",
                details={"expired_at": _ensure_utc(approval.expires_at).isoformat()},
            )

        # Gate 5: Re-run deterministic policy validator
        policy_result = self._validator.validate(action, target_service)
        if not policy_result.passed:
            action.policy_validation_status = "failed"
            action.policy_violations_json = policy_result.violations
            await db.commit()
            raise OpsDomainError(
                status_code=422,
                code="POLICY_VIOLATION",
                message="Execution blocked by policy validation.",
                details={"violations": policy_result.violations},
            )

        # Transition incident approved -> executing
        await IncidentStateMachine.transition(
            db,
            incident,
            "executing",
            actor=user.email,
            sse_broker=sse_broker,
            audit_logger=audit_logger,
        )
        action.status = "executing"
        action.updated_at = now
        await db.flush()

        command_summary = f"{action.action_type} --service {target_service.name}"
        execution_run = ExecutionRun(
            id=uuid4(),
            incident_id=incident.id,
            remediation_action_id=action.id,
            approval_id=approval.id,
            idempotency_key=idempotency_key,
            status="running",
            sandbox_target=f"sandbox://{target_service.name}",
            command_summary=command_summary,
            result_json={},
            started_at=now,
        )
        execution_run = await self._repo.create_execution_run(db, execution_run)

        await sse_broker.publish(
            incident.id,
            "execution.started",
            {
                "execution_run_id": str(execution_run.id),
                "remediation_action_id": str(action.id),
                "sandbox_target": execution_run.sandbox_target,
                "command_summary": command_summary,
            },
            actor=user.email,
        )

        store = self._sandbox if self._sandbox is not None else SandboxStateStore()
        artifacts = (
            self._artifacts if self._artifacts is not None else ArtifactService()
        )

        try:
            stdout_text, result_json = _apply_sandbox_mutation(
                store,
                action=action,
                target_service=target_service,
                incident=incident,
            )
            raw_artifact = await artifacts.store_text(
                db,
                artifact_type="execution_output",
                text=stdout_text,
                content_type="text/plain",
                metadata={
                    "incident_id": str(incident.id),
                    "execution_run_id": str(execution_run.id),
                    "remediation_action_id": str(action.id),
                },
            )
            completed_at = datetime.now(timezone.utc)
            execution_run.stdout_artifact_id = raw_artifact.id
            execution_run.result_json = result_json
            execution_run.status = "succeeded"
            execution_run.completed_at = completed_at
            action.status = "executed"
            action.updated_at = completed_at
            await db.flush()
        except Exception as exc:
            completed_at = datetime.now(timezone.utc)
            execution_run.status = "failed"
            execution_run.error_message = str(exc)
            execution_run.completed_at = completed_at
            action.status = "failed"
            action.updated_at = completed_at
            await db.flush()

            await sse_broker.publish(
                incident.id,
                "execution.completed",
                {
                    "execution_run_id": str(execution_run.id),
                    "remediation_action_id": str(action.id),
                    "status": "failed",
                    "error_message": str(exc),
                },
                actor="sandbox_executor",
            )
            await audit_logger.log(
                db,
                actor_type="system",
                actor_id="sandbox_executor",
                action="remediation.execution_failed",
                resource_type="execution_run",
                resource_id=str(execution_run.id),
                incident_id=incident.id,
                details={"error": str(exc)},
                ip_address=ip_address,
            )
            await IncidentStateMachine.transition(
                db,
                incident,
                "investigating",
                actor="sandbox_executor",
                sse_broker=sse_broker,
                audit_logger=audit_logger,
            )
            raise OpsDomainError(
                status_code=500,
                code="SANDBOX_EXECUTION_FAILED",
                message=f"Sandbox execution failed: {exc}",
            ) from exc

        await sse_broker.publish(
            incident.id,
            "execution.completed",
            {
                "execution_run_id": str(execution_run.id),
                "remediation_action_id": str(action.id),
                "status": "succeeded",
                "error_message": None,
            },
            actor="sandbox_executor",
        )

        await audit_logger.log(
            db,
            actor_type="user",
            actor_id=str(user.id),
            action="remediation.executed",
            resource_type="execution_run",
            resource_id=str(execution_run.id),
            incident_id=incident.id,
            details={
                "remediation_action_id": str(action.id),
                "approval_id": str(approval.id),
                "idempotency_key": idempotency_key,
                "stdout_artifact_id": str(execution_run.stdout_artifact_id),
            },
            ip_address=ip_address,
        )

        await IncidentStateMachine.transition(
            db,
            incident,
            "verifying_recovery",
            actor="sandbox_executor",
            sse_broker=sse_broker,
            audit_logger=audit_logger,
        )

        verifier = (
            self._verifier
            if self._verifier is not None
            else RecoveryVerifier(repo=self._repo, sandbox_store=store)
        )
        verification = await verifier.verify(
            db,
            incident=incident,
            execution_run=execution_run,
            target_service=target_service,
            actor=user,
            sse_broker=sse_broker,
            audit_logger=audit_logger,
            investigation_trigger=investigation_trigger,
            ip_address=ip_address,
        )

        return execution_run, verification, incident, False
