from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.core.interfaces import (
    AuditLoggerProtocol,
    InvestigationTriggerProtocol,
    SSEBrokerProtocol,
)
from app.db.models import ExecutionRun, Incident, RecoveryVerification, Service
from app.fixtures.sandbox_state import SandboxStateStore
from app.ops.auth.auth_provider import AuthenticatedUserData
from app.repositories.ops_repo import OpsRepository
from app.services.state_machine import IncidentStateMachine
from sqlalchemy.ext.asyncio import AsyncSession


def _read_service_metrics(
    store: Any, service_name: str, incident: Incident
) -> dict[str, Any]:
    """Read simulated health metrics from SandboxStateStore via flexible protocol."""
    if hasattr(store, "get_service_metrics"):
        metrics = store.get_service_metrics(
            service_name, scenario_id=incident.scenario_id
        )
        if isinstance(metrics, dict):
            return dict(metrics)

    if hasattr(store, "get_state"):
        state = store.get_state()
        if isinstance(state, dict):
            services_map = state.get("services", {})
            if service_name in services_map and isinstance(
                services_map[service_name], dict
            ):
                return dict(services_map[service_name])

    if hasattr(store, "services") and isinstance(store.services, dict):
        svc = store.services.get(service_name)
        if isinstance(svc, dict):
            return dict(svc)

    # Conservative default healthy metrics if no store fixture found
    return {
        "error_rate_pct": 0.2,
        "latency_p95_ms": 120.0,
        "resource_saturation_pct": 28.0,
        "oom_kills": 0,
    }


class RecoveryVerifier:
    """Evaluates deterministic post-remediation recovery checks against SandboxStateStore."""

    ERROR_RATE_THRESHOLD_PCT = 1.0
    LATENCY_P95_THRESHOLD_MS = 350.0
    SATURATION_THRESHOLD_PCT = 70.0

    def __init__(
        self,
        *,
        repo: OpsRepository | None = None,
        sandbox_store: SandboxStateStore | None = None,
    ) -> None:
        self._repo = repo or OpsRepository()
        self._sandbox = sandbox_store

    def _get_sandbox(self) -> SandboxStateStore:
        if self._sandbox is not None:
            return self._sandbox
        return SandboxStateStore()

    async def verify(
        self,
        db: AsyncSession,
        *,
        incident: Incident,
        execution_run: ExecutionRun,
        target_service: Service,
        actor: AuthenticatedUserData,
        sse_broker: SSEBrokerProtocol,
        audit_logger: AuditLoggerProtocol,
        investigation_trigger: InvestigationTriggerProtocol,
        ip_address: str | None = None,
    ) -> RecoveryVerification:
        store = self._get_sandbox()
        metrics = _read_service_metrics(store, target_service.name, incident)

        error_rate = float(metrics.get("error_rate_pct", 0.2))
        latency_p95 = float(metrics.get("latency_p95_ms", 120.0))
        saturation = float(metrics.get("resource_saturation_pct", 25.0))

        checks = [
            {
                "name": "error_rate_below_threshold",
                "passed": error_rate <= self.ERROR_RATE_THRESHOLD_PCT,
                "observed": f"{error_rate:.2f}%",
                "threshold": f"<= {self.ERROR_RATE_THRESHOLD_PCT:.2f}%",
            },
            {
                "name": "latency_p95_below_threshold",
                "passed": latency_p95 <= self.LATENCY_P95_THRESHOLD_MS,
                "observed": f"{latency_p95:.1f}ms",
                "threshold": f"<= {self.LATENCY_P95_THRESHOLD_MS:.1f}ms",
            },
            {
                "name": "resource_saturation_below_threshold",
                "passed": saturation <= self.SATURATION_THRESHOLD_PCT,
                "observed": f"{saturation:.1f}%",
                "threshold": f"<= {self.SATURATION_THRESHOLD_PCT:.1f}%",
            },
        ]

        all_passed = all(c["passed"] for c in checks)
        now = datetime.now(timezone.utc)

        if all_passed:
            status = "passed"
            summary = (
                f"Recovery verified for {target_service.name}: "
                f"error_rate={error_rate:.2f}%, p95={latency_p95:.1f}ms, saturation={saturation:.1f}%."
            )
        else:
            failed_names = [c["name"] for c in checks if not c["passed"]]
            status = "failed"
            summary = (
                f"Recovery verification failed for {target_service.name} "
                f"on checks {', '.join(failed_names)} "
                f"(error_rate={error_rate:.2f}%, p95={latency_p95:.1f}ms, saturation={saturation:.1f}%)."
            )

        from uuid import uuid4

        verification = RecoveryVerification(
            id=uuid4(),
            incident_id=incident.id,
            execution_run_id=execution_run.id,
            status=status,
            checks_json=checks,
            metrics_snapshot_json=metrics,
            summary=summary,
            verified_at=now,
        )
        saved = await self._repo.create_recovery_verification(db, verification)

        await sse_broker.publish(
            incident.id,
            "recovery.verified",
            {
                "verification_id": str(saved.id),
                "execution_run_id": str(execution_run.id),
                "status": status,
                "summary": summary,
            },
            actor="recovery_verifier",
        )

        if all_passed:
            detected_at = incident.detected_at
            if detected_at.tzinfo is None:
                detected_at = detected_at.replace(tzinfo=timezone.utc)
            else:
                detected_at = detected_at.astimezone(timezone.utc)
            mttr_seconds = max(1, int((now - detected_at).total_seconds()))
            incident.resolved_at = now
            incident.mttr_seconds = mttr_seconds
            await db.flush()

            await IncidentStateMachine.transition(
                db,
                incident,
                "resolved",
                actor=actor.email,
                sse_broker=sse_broker,
                audit_logger=audit_logger,
            )

            await sse_broker.publish(
                incident.id,
                "incident.resolved",
                {
                    "incident_key": incident.incident_key,
                    "resolved_at": now.isoformat(),
                    "mttr_seconds": mttr_seconds,
                    "knowledge_article_id": None,
                },
                actor="recovery_verifier",
            )

            await audit_logger.log(
                db,
                actor_type="system",
                actor_id="recovery_verifier",
                action="incident.resolved",
                resource_type="incident",
                resource_id=str(incident.id),
                incident_id=incident.id,
                details={
                    "verification_id": str(saved.id),
                    "mttr_seconds": mttr_seconds,
                    "checks": checks,
                },
                ip_address=ip_address,
            )
        else:
            await audit_logger.log(
                db,
                actor_type="system",
                actor_id="recovery_verifier",
                action="recovery.failed_reinvestigating",
                resource_type="recovery_verification",
                resource_id=str(saved.id),
                incident_id=incident.id,
                details={"checks": checks, "summary": summary},
                ip_address=ip_address,
            )

            await IncidentStateMachine.transition(
                db,
                incident,
                "investigating",
                actor="recovery_verifier",
                sse_broker=sse_broker,
                audit_logger=audit_logger,
            )

            await investigation_trigger.start_investigation(
                db,
                incident.id,
                trigger_reason="failed_recovery",
                feedback_text=summary,
                target_agents=None,
            )

        return saved
