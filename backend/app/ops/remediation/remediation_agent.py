from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

from app.core.interfaces import (
    AuditLoggerProtocol,
    LLMProviderProtocol,
    SSEBrokerProtocol,
)
from app.db.models import RemediationAction, Service
from app.ops.exceptions import OpsDomainError
from app.ops.remediation.catalog import ALLOWLISTED_ACTIONS, compute_parameters_sha256
from app.ops.remediation.policy_validator import PolicyValidator
from app.repositories.ops_repo import OpsRepository
from app.schemas.remediation import RemediationAgentOutput, RemediationProposalItem
from app.services.state_machine import IncidentStateMachine
from sqlalchemy.ext.asyncio import AsyncSession


class RemediationAgent:
    """Drafts structured allowlisted remediation proposals from RCA hypotheses and validates policies."""

    def __init__(
        self,
        *,
        llm_provider: LLMProviderProtocol | None = None,
        policy_validator: PolicyValidator | None = None,
        repo: OpsRepository | None = None,
    ) -> None:
        self._llm = llm_provider
        self._validator = policy_validator or PolicyValidator()
        self._repo = repo or OpsRepository()

    def _deterministic_fallback_proposal(
        self,
        *,
        incident: Any,
        hypothesis: Any,
        primary_service: Service,
    ) -> list[RemediationProposalItem]:
        scenario_id = getattr(incident, "scenario_id", None) or ""
        text = f"{hypothesis.title} {hypothesis.description} {incident.title}".lower()
        svc_name = primary_service.name

        if scenario_id in ("SCN-01", "SCN-01-R") or (
            not scenario_id
            and "pool" in text
            and ("checkout" in text or "deploy" in text)
        ):
            target_ver = (
                "v2.13.4" if primary_service.current_version != "v2.13.4" else "v2.13.3"
            )
            return [
                RemediationProposalItem(
                    action_type="rollback_deployment",
                    target_service=svc_name,
                    title=f"Rollback {svc_name} to {target_ver}",
                    description=(
                        f"Roll back {svc_name} from {primary_service.current_version} to {target_ver} "
                        "to eliminate the unclosed DB session leak."
                    ),
                    parameters={
                        "target_version": target_version_value(target_ver),
                        "reason": f"Mitigate {hypothesis.title[:160]}",
                    },
                    risk_level="medium",
                    rollback_plan={
                        "strategy": "redeploy_version",
                        "restore_version": primary_service.current_version,
                        "steps": [
                            f"Redeploy {svc_name}@{primary_service.current_version} if rollback degrades health."
                        ],
                    },
                    expected_impact="Restore orders-db connection pool utilization below 30% and clear 504 errors.",
                )
            ]

        if scenario_id == "SCN-02" or (
            not scenario_id and ("circuit" in text or "payment-gateway-proxy" in text)
        ):
            return [
                RemediationProposalItem(
                    action_type="toggle_feature_flag",
                    target_service=svc_name,
                    title=f"Enable payment circuit breaker on {svc_name}",
                    description="Enable payment_circuit_breaker feature flag to shed upstream timeout storms.",
                    parameters={
                        "flag_name": "payment_circuit_breaker",
                        "enabled": True,
                    },
                    risk_level="low",
                    rollback_plan={
                        "strategy": "disable_feature_flag",
                        "steps": [
                            "Set payment_circuit_breaker=false via feature flag service."
                        ],
                    },
                    expected_impact="Prevent thread-pool exhaustion in order-service and stop 503 cascade.",
                )
            ]

        if scenario_id == "SCN-03" or (
            not scenario_id and ("memory" in text or "oom" in text)
        ):
            target_ver = (
                "v1.8.2" if primary_service.current_version != "v1.8.2" else "v1.8.1"
            )
            return [
                RemediationProposalItem(
                    action_type="rollback_deployment",
                    target_service=svc_name,
                    title=f"Rollback {svc_name} config/release to {target_ver}",
                    description="Revert LRU cache TTL config regression causing unbounded heap growth.",
                    parameters={
                        "target_version": target_ver,
                        "reason": "Revert cfg-inv-cache-ttl-9999 memory leak regression.",
                    },
                    risk_level="medium",
                    rollback_plan={
                        "strategy": "redeploy_version",
                        "restore_version": primary_service.current_version,
                        "steps": [
                            f"Restore {primary_service.current_version} if needed."
                        ],
                    },
                    expected_impact="Stabilize heap memory below 55% and stop OOMKill restart loops.",
                )
            ]

        if scenario_id == "SCN-04" or (
            not scenario_id
            and ("credential" in text or "brute" in text or "198.51.100.0/24" in text)
        ):
            return [
                RemediationProposalItem(
                    action_type="block_ip_range",
                    target_service=svc_name,
                    title=f"Block credential-stuffing CIDR 198.51.100.0/24 on {svc_name}",
                    description="Apply temporary WAF IP range block for attacking subnet 198.51.100.0/24.",
                    parameters={"cidr": "198.51.100.0/24", "ttl_minutes": 120},
                    risk_level="high",
                    rollback_plan={
                        "strategy": "remove_waf_rule",
                        "steps": [
                            "Remove CIDR 198.51.100.0/24 from WAF deny list immediately."
                        ],
                    },
                    expected_impact="Drop auth failure rate by >95% and restore normal login latency.",
                )
            ]

        return [
            RemediationProposalItem(
                action_type="restart_service",
                target_service=svc_name,
                title=f"Controlled rolling restart of {svc_name}",
                description=f"Execute a rolling restart of {svc_name} to clear transient saturation.",
                parameters={"rolling": True, "max_unavailable": 1},
                risk_level="low",
                rollback_plan={
                    "strategy": "halt_rollout",
                    "steps": [
                        "Pause rolling restart and inspect pod readiness probes."
                    ],
                },
                expected_impact="Clear stuck workers and restore baseline request latency.",
            )
        ]

    async def _draft_with_llm(
        self,
        *,
        incident: Any,
        hypothesis: Any,
        evidence_list: list[Any],
        services: list[Service],
        primary_service: Service,
    ) -> list[RemediationProposalItem]:
        if self._llm is None:
            return self._deterministic_fallback_proposal(
                incident=incident,
                hypothesis=hypothesis,
                primary_service=primary_service,
            )

        catalog_summary = {
            k: {"default_risk": v.default_risk, "required_keys": list(v.required_keys)}
            for k, v in ALLOWLISTED_ACTIONS.items()
        }
        system_prompt = (
            "You are the Remediation Agent for an Enterprise Incident War Room. "
            "Propose safe, allowlisted remediations strictly matching the catalog schema. "
            "Never propose actions outside the allowlist, and always include a rollback_plan."
        )
        user_payload = {
            "incident_id": str(incident.id),
            "scenario_id": incident.scenario_id,
            "incident_title": incident.title,
            "severity": str(incident.severity),
            "primary_service": {
                "name": primary_service.name,
                "current_version": primary_service.current_version,
                "tier": str(primary_service.tier),
                "replicas": primary_service.replicas,
            },
            "hypothesis": {
                "id": str(hypothesis.id),
                "title": hypothesis.title,
                "description": hypothesis.description,
                "confidence": float(hypothesis.confidence),
            },
            "evidence_titles": [e.title for e in evidence_list[:10]],
            "available_services": [s.name for s in services],
            "allowlisted_catalog": catalog_summary,
        }
        try:
            output = await self._llm.generate_structured(
                system_prompt=system_prompt,
                user_prompt=json.dumps(user_payload),
                response_schema=RemediationAgentOutput,
                temperature=0.1,
            )
            if isinstance(output, RemediationAgentOutput) and output.proposed_actions:
                return output.proposed_actions
            if isinstance(output, dict) and output.get("proposed_actions"):
                parsed = RemediationAgentOutput.model_validate(output)
                if parsed.proposed_actions:
                    return parsed.proposed_actions
        except Exception:
            # Fall back to deterministic proposal if LLM returns malformed output or errors
            pass

        return self._deterministic_fallback_proposal(
            incident=incident,
            hypothesis=hypothesis,
            primary_service=primary_service,
        )

    async def propose_remediations(
        self,
        db: AsyncSession,
        *,
        incident_id: UUID,
        hypothesis_id: UUID | None,
        actor_id: str,
        sse_broker: SSEBrokerProtocol,
        audit_logger: AuditLoggerProtocol,
        ip_address: str | None = None,
    ) -> list[RemediationAction]:
        incident = await self._repo.get_incident(db, incident_id)
        if incident is None:
            raise OpsDomainError(
                status_code=404,
                code="INCIDENT_NOT_FOUND",
                message=f"Incident {incident_id} not found.",
            )

        if str(incident.status) not in ("rca_ready", "remediation_proposed"):
            raise OpsDomainError(
                status_code=409,
                code="INVALID_STATE_TRANSITION",
                message=(
                    f"Cannot propose remediation while incident status is '{incident.status}'. "
                    "Incident must be in 'rca_ready' state."
                ),
                details={"current_status": str(incident.status)},
            )

        latest_run = await self._repo.get_latest_investigation_run(db, incident_id)
        if hypothesis_id is not None:
            hypothesis = await self._repo.get_hypothesis(db, hypothesis_id)
            if hypothesis is None or hypothesis.incident_id != incident_id:
                raise OpsDomainError(
                    status_code=404,
                    code="HYPOTHESIS_NOT_FOUND",
                    message=f"Hypothesis {hypothesis_id} not found for incident {incident_id}.",
                )
        else:
            run_id = latest_run.id if latest_run else None
            hypothesis = await self._repo.get_top_hypothesis(db, incident_id, run_id)
            if hypothesis is None:
                raise OpsDomainError(
                    status_code=409,
                    code="NO_HYPOTHESIS_AVAILABLE",
                    message="No root cause hypothesis exists yet for this incident.",
                )

        services = await self._repo.list_services(db)
        services_by_name = {s.name: s for s in services}
        services_by_id = {s.id: s for s in services}

        primary_service: Service | None = None
        if incident.primary_service_id is not None:
            primary_service = services_by_id.get(incident.primary_service_id)
        if primary_service is None and services:
            primary_service = services[0]
        if primary_service is None:
            raise OpsDomainError(
                status_code=409,
                code="NO_TARGET_SERVICE",
                message="No services registered to target for remediation.",
            )

        evidence_list = await self._repo.list_evidence_for_incident(
            db, incident_id, hypothesis.investigation_run_id
        )
        proposals = await self._draft_with_llm(
            incident=incident,
            hypothesis=hypothesis,
            evidence_list=evidence_list,
            services=services,
            primary_service=primary_service,
        )

        if str(incident.status) == "rca_ready":
            await IncidentStateMachine.transition(
                db,
                incident,
                "remediation_proposed",
                actor=actor_id,
                sse_broker=sse_broker,
                audit_logger=audit_logger,
            )

        created_actions: list[RemediationAction] = []
        any_passed = False

        for proposal in proposals:
            target_service = services_by_name.get(
                proposal.target_service, primary_service
            )
            params_sha = compute_parameters_sha256(proposal.parameters)
            action = RemediationAction(
                id=uuid4(),
                incident_id=incident.id,
                investigation_run_id=hypothesis.investigation_run_id,
                hypothesis_id=hypothesis.id,
                action_type=proposal.action_type,
                target_service_id=target_service.id,
                title=proposal.title,
                description=proposal.description,
                parameters_json=proposal.parameters,
                parameters_sha256=params_sha,
                version=1,
                risk_level=proposal.risk_level,
                rollback_plan_json=proposal.rollback_plan,
                expected_impact=proposal.expected_impact,
                policy_validation_status="pending",
                policy_violations_json=[],
                status="proposed",
            )
            policy_result = self._validator.validate(action, target_service)
            action.policy_validation_status = policy_result.status
            action.policy_violations_json = policy_result.violations
            if policy_result.passed:
                action.status = "pending_approval"
                any_passed = True

            saved = await self._repo.create_remediation_action(db, action)
            created_actions.append(saved)

            await sse_broker.publish(
                incident.id,
                "remediation.proposed",
                {
                    "remediation_action_id": str(saved.id),
                    "action_type": str(saved.action_type),
                    "target_service": target_service.name,
                    "risk_level": str(saved.risk_level),
                    "version": saved.version,
                    "parameters_sha256": saved.parameters_sha256,
                },
                actor="remediation_agent",
            )

            if policy_result.passed:
                await sse_broker.publish(
                    incident.id,
                    "approval.requested",
                    {
                        "remediation_action_id": str(saved.id),
                        "version": saved.version,
                        "parameters_sha256": saved.parameters_sha256,
                        "risk_level": str(saved.risk_level),
                    },
                    actor="remediation_agent",
                )

            await audit_logger.log(
                db,
                actor_type="agent",
                actor_id="remediation_agent",
                action="remediation.proposed",
                resource_type="remediation_action",
                resource_id=str(saved.id),
                incident_id=incident.id,
                details={
                    "action_type": str(saved.action_type),
                    "target_service": target_service.name,
                    "parameters_sha256": saved.parameters_sha256,
                    "policy_validation_status": saved.policy_validation_status,
                },
                ip_address=ip_address,
            )

        if any_passed and str(incident.status) == "remediation_proposed":
            await IncidentStateMachine.transition(
                db,
                incident,
                "pending_approval",
                actor="remediation_agent",
                sse_broker=sse_broker,
                audit_logger=audit_logger,
            )

        return created_actions


def target_version_value(version: str) -> str:
    return version
