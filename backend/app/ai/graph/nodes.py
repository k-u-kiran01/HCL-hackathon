from __future__ import annotations

import logging
import time
from typing import Any
from uuid import UUID, uuid4

from langgraph.types import Send

from app.ai._compat import AuditLoggerProtocol, LLMProviderProtocol, SSEBrokerProtocol, VectorSearchProtocol
from app.ai.agents import (
    KnowledgeRetrievalAgent,
    LogAnalysisAgent,
    MonitoringAgent,
    RootCauseAgent,
    SecurityAgent,
)
from app.ai.graph.state import InvestigationState
from app.ai.scoring import ContradictionDetector, EvidenceValidator, HeuristicConfidenceScorer
from app.schemas.agent import SpecialistAgentInput

logger = logging.getLogger(__name__)

ALL_SPECIALIST_AGENTS: tuple[str, ...] = (
    "monitoring_agent",
    "log_analysis_agent",
    "security_agent",
    "knowledge_retrieval_agent",
)

NODE_BY_AGENT: dict[str, str] = {
    "monitoring_agent": "monitoring_node",
    "log_analysis_agent": "log_analysis_node",
    "security_agent": "security_node",
    "knowledge_retrieval_agent": "knowledge_retrieval_node",
}

_FEEDBACK_KEYWORDS: dict[str, tuple[str, ...]] = {
    "security_agent": ("security", "auth", "ip", "cidr", "waf", "brute", "login", "token", "attack"),
    "log_analysis_agent": ("log", "stack", "exception", "trace", "error", "oom", "timeout"),
    "monitoring_agent": ("metric", "cpu", "memory", "pool", "latency", "deploy", "replica", "heap", "rss"),
    "knowledge_retrieval_agent": ("past", "similar", "runbook", "postmortem", "history", "prior", "knowledge"),
}


def select_target_agents_from_feedback(feedback_text: str | None) -> list[str]:
    """Deterministically map engineer feedback keywords to specialist agents."""
    if not feedback_text or not feedback_text.strip():
        return list(ALL_SPECIALIST_AGENTS)
    lowered = feedback_text.lower()
    selected = [
        agent
        for agent, keywords in _FEEDBACK_KEYWORDS.items()
        if any(kw in lowered for kw in keywords)
    ]
    return selected if selected else list(ALL_SPECIALIST_AGENTS)


class InvestigationGraphNodes:
    """Container binding dependencies (LLM, RAG, SSE, Audit, Repo) to LangGraph node functions."""

    def __init__(
        self,
        *,
        llm_provider: LLMProviderProtocol,
        retriever: VectorSearchProtocol,
        sse_broker: SSEBrokerProtocol | None = None,
        audit_logger: AuditLoggerProtocol | None = None,
        persistence_callback: Any | None = None,
        prior_findings_loader: Any | None = None,
        max_retries: int = 2,
        backoff_seconds: tuple[float, ...] = (0.5, 1.5),
    ) -> None:
        self.llm_provider = llm_provider
        self.retriever = retriever
        self.sse_broker = sse_broker
        self.audit_logger = audit_logger
        self.persistence_callback = persistence_callback
        self.prior_findings_loader = prior_findings_loader
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds

        self.monitoring_agent = MonitoringAgent(llm_provider)
        self.log_analysis_agent = LogAnalysisAgent(llm_provider)
        self.security_agent = SecurityAgent(llm_provider)
        self.knowledge_agent = KnowledgeRetrievalAgent(llm_provider, retriever)
        self.root_cause_agent = RootCauseAgent(llm_provider)

    async def _emit_sse(
        self,
        incident_id: str,
        event_type: str,
        payload: dict[str, Any],
        actor: str = "system",
    ) -> None:
        if self.sse_broker is None:
            return
        try:
            await self.sse_broker.publish(
                UUID(str(incident_id)),
                event_type,
                payload,
                actor=actor,
            )
        except Exception as exc:
            logger.warning("Failed to publish SSE %s: %s", event_type, exc)

    async def load_context(self, state: InvestigationState) -> dict[str, Any]:
        """Validate/normalize initial investigation context and valid_source_ref_ids."""
        valid_ids = set(str(x) for x in (state.get("valid_source_ref_ids") or set()))
        for ev in state.get("correlated_events") or []:
            if ev.get("id"):
                valid_ids.add(str(ev["id"]))
        for svc in (state.get("service_topology") or {}).get("services", []):
            if isinstance(svc, dict) and svc.get("id"):
                valid_ids.add(str(svc["id"]))

        return {
            "valid_source_ref_ids": valid_ids,
            "status": "running",
        }

    async def route_specialists(self, state: InvestigationState) -> dict[str, Any]:
        """Select specialist agents for fan-out and carry forward unchanged prior findings."""
        trigger = str(state.get("trigger_reason") or "initial")
        requested_targets = [
            t for t in (state.get("target_agents") or []) if t in NODE_BY_AGENT
        ]

        if trigger == "initial":
            chosen = list(ALL_SPECIALIST_AGENTS)
        elif trigger in ("rejection_feedback", "failed_recovery"):
            chosen = requested_targets or select_target_agents_from_feedback(state.get("feedback_text"))
        else:
            chosen = requested_targets or list(ALL_SPECIALIST_AGENTS)

        carried_outputs: list[dict[str, Any]] = []
        if trigger in ("rejection_feedback", "failed_recovery") and len(chosen) < len(ALL_SPECIALIST_AGENTS):
            unchanged = [a for a in ALL_SPECIALIST_AGENTS if a not in chosen]
            if self.prior_findings_loader is not None and unchanged:
                try:
                    prior_findings = await self.prior_findings_loader(
                        state["incident_id"], unchanged
                    )
                    for pf in prior_findings:
                        pf_copy = dict(pf)
                        pf_copy["carried_forward"] = True
                        carried_outputs.append(pf_copy)
                except Exception as exc:
                    logger.warning("Failed to load prior findings for carry-forward: %s", exc)

        await self._emit_sse(
            state["incident_id"],
            "investigation.started",
            {
                "investigation_run_id": state["investigation_run_id"],
                "run_number": state["run_number"],
                "trigger_reason": trigger,
                "target_agents": chosen,
            },
            actor="investigation_orchestrator",
        )

        return {
            "target_agents": chosen,
            "agent_outputs": carried_outputs,
        }

    @staticmethod
    def fan_out_specialists(state: InvestigationState) -> list[Send]:
        """Conditional edge returning LangGraph Send() objects for parallel specialist nodes."""
        targets = state.get("target_agents") or list(ALL_SPECIALIST_AGENTS)
        return [Send(NODE_BY_AGENT[agent], state) for agent in targets if agent in NODE_BY_AGENT]

    async def _run_specialist_node(
        self,
        state: InvestigationState,
        agent_name: str,
        runner: Any,
    ) -> dict[str, Any]:
        incident_id = state["incident_id"]
        run_id = state["investigation_run_id"]
        ctx = state.get("incident_context") or {}

        await self._emit_sse(
            incident_id,
            "agent.started",
            {"investigation_run_id": run_id, "agent_name": agent_name},
            actor=agent_name,
        )

        agent_input = SpecialistAgentInput(
            incident_id=UUID(str(incident_id)),
            investigation_run_id=UUID(str(run_id)),
            incident_title=str(ctx.get("title") or "Production Incident"),
            incident_severity=str(ctx.get("severity") or "sev2"),
            primary_service=str(ctx.get("primary_service") or "unknown"),
            events=list(state.get("correlated_events") or []),
            service_topology=dict(state.get("service_topology") or {}),
            feedback_text=state.get("feedback_text"),
            prior_hypotheses=list(state.get("prior_hypotheses") or []),
        )

        started = time.perf_counter()
        try:
            output, retry_count, token_usage = await runner.run(
                agent_input,
                max_retries=self.max_retries,
                backoff_seconds=self.backoff_seconds,
            )
            latency_ms = max(1, int((time.perf_counter() - started) * 1000))
            out_dict = output.model_dump(mode="json")
            out_dict["status"] = "completed"
            out_dict["latency_ms"] = latency_ms
            out_dict["retry_count"] = retry_count
            out_dict["token_usage_json"] = token_usage

            await self._emit_sse(
                incident_id,
                "agent.completed",
                {
                    "investigation_run_id": run_id,
                    "agent_name": agent_name,
                    "status": "completed",
                    "confidence": float(output.confidence),
                    "evidence_count": len(output.evidence_refs),
                    "latency_ms": latency_ms,
                },
                actor=agent_name,
            )
            return {"agent_outputs": [out_dict]}

        except Exception as exc:
            latency_ms = max(1, int((time.perf_counter() - started) * 1000))
            err_msg = f"{type(exc).__name__}: {exc}"
            logger.error("Specialist %s failed: %s", agent_name, err_msg)

            await self._emit_sse(
                incident_id,
                "agent.failed",
                {
                    "investigation_run_id": run_id,
                    "agent_name": agent_name,
                    "error_message": err_msg[:500],
                    "retry_count": self.max_retries,
                },
                actor=agent_name,
            )

            failed_record = {
                "agent_name": agent_name,
                "status": "failed",
                "summary": f"{agent_name} failed after retries: {err_msg}"[:2000],
                "evidence_refs": [],
                "confidence": 0.0,
                "relevant_services": [],
                "limitations": [err_msg],
                "recommended_follow_up_checks": [f"Manually review {agent_name} telemetry."],
                "insufficient_evidence": True,
                "structured_details": {},
                "latency_ms": latency_ms,
                "retry_count": self.max_retries,
                "token_usage_json": {},
            }
            error_entry = {
                "agent_name": agent_name,
                "error_message": err_msg,
                "retry_count": self.max_retries,
            }
            return {
                "agent_outputs": [failed_record],
                "agent_errors": [error_entry],
            }

    async def monitoring_node(self, state: InvestigationState) -> dict[str, Any]:
        return await self._run_specialist_node(state, "monitoring_agent", self.monitoring_agent)

    async def log_analysis_node(self, state: InvestigationState) -> dict[str, Any]:
        return await self._run_specialist_node(state, "log_analysis_agent", self.log_analysis_agent)

    async def security_node(self, state: InvestigationState) -> dict[str, Any]:
        return await self._run_specialist_node(state, "security_agent", self.security_agent)

    async def knowledge_retrieval_node(self, state: InvestigationState) -> dict[str, Any]:
        return await self._run_specialist_node(state, "knowledge_retrieval_agent", self.knowledge_agent)

    async def aggregate_and_validate_evidence(self, state: InvestigationState) -> dict[str, Any]:
        """Deterministically validate all evidence_refs against valid_source_ref_ids."""
        valid_ids = set(str(x) for x in (state.get("valid_source_ref_ids") or set()))
        events = state.get("correlated_events") or []
        event_artifact_map: dict[str, Any] = {
            str(ev["id"]): ev.get("raw_artifact_id") for ev in events if ev.get("id")
        }

        validated_records: list[dict[str, Any]] = []
        total_rejected = 0
        seen_keys: set[tuple[str, str]] = set()
        incident_id = state["incident_id"]
        run_id = state["investigation_run_id"]

        for out in state.get("agent_outputs") or []:
            if out.get("status") != "completed":
                continue
            agent_name = str(out.get("agent_name") or "unknown")
            raw_refs = out.get("evidence_refs") or []
            valid_refs, rejected, warnings = EvidenceValidator.validate_with_warnings(
                raw_refs=raw_refs,
                valid_source_ref_ids=valid_ids,
                event_artifact_map=event_artifact_map,
            )
            total_rejected += rejected
            if warnings:
                limitations = list(out.get("limitations") or [])
                limitations.extend(warnings)
                out["limitations"] = limitations

            for ref in valid_refs:
                dedup_key = (agent_name, str(ref.source_ref_id))
                if dedup_key in seen_keys:
                    continue
                seen_keys.add(dedup_key)

                ev_id = str(uuid4())
                record = {
                    "id": ev_id,
                    "incident_id": incident_id,
                    "investigation_run_id": run_id,
                    "discovered_by_agent": agent_name,
                    "source_type": ref.source_type,
                    "source_ref_id": str(ref.source_ref_id),
                    "raw_artifact_id": str(ref.raw_artifact_id) if ref.raw_artifact_id else None,
                    "title": ref.title,
                    "excerpt": ref.excerpt,
                    "metadata_json": dict(ref.metadata),
                    "relevance_score": float(ref.relevance_score),
                    "is_contradictory": bool(ref.is_contradictory),
                }
                validated_records.append(record)

                await self._emit_sse(
                    incident_id,
                    "evidence.discovered",
                    {
                        "investigation_run_id": run_id,
                        "evidence_id": ev_id,
                        "source_type": ref.source_type,
                        "title": ref.title,
                        "relevance_score": float(ref.relevance_score),
                        "is_contradictory": bool(ref.is_contradictory),
                    },
                    actor=agent_name,
                )

        # Track retries per agent
        retry_counts: dict[str, int] = dict(state.get("retry_counts") or {})
        for out in state.get("agent_outputs") or []:
            if out.get("agent_name") and "retry_count" in out:
                retry_counts[str(out["agent_name"])] = int(out["retry_count"])

        # Check if ALL targeted specialists failed
        specialist_outs = [
            o for o in (state.get("agent_outputs") or []) if o.get("agent_name") in ALL_SPECIALIST_AGENTS
        ]
        completed_specialists = [o for o in specialist_outs if o.get("status") == "completed"]
        all_failed = len(specialist_outs) > 0 and len(completed_specialists) == 0

        return {
            "validated_evidence": validated_records,
            "rejected_evidence_count": total_rejected,
            "insufficient_evidence": len(validated_records) == 0,
            "retry_counts": retry_counts,
            "status": "failed" if all_failed else "running",
        }

    async def detect_contradictions(self, state: InvestigationState) -> dict[str, Any]:
        """Run deterministic contradiction & distractor detection on validated evidence."""
        evidence = [dict(e) for e in (state.get("validated_evidence") or [])]
        ctx = state.get("incident_context") or {}
        contradictions = ContradictionDetector.detect(
            evidence_list=evidence,
            agent_outputs=list(state.get("agent_outputs") or []),
            service_topology=state.get("service_topology"),
            primary_service=ctx.get("primary_service"),
        )
        return {
            "validated_evidence": evidence,
            "contradictions": contradictions,
        }

    async def generate_ranked_rca(self, state: InvestigationState) -> dict[str, Any]:
        """Synthesize ranked RCA hypotheses and apply transparent heuristic confidence scoring."""
        incident_id = state["incident_id"]
        run_id = state["investigation_run_id"]
        ctx = state.get("incident_context") or {}
        agent_outputs = list(state.get("agent_outputs") or [])
        validated_evidence = list(state.get("validated_evidence") or [])
        contradictions = list(state.get("contradictions") or [])
        topo = dict(state.get("service_topology") or {})

        if state.get("status") == "failed":
            return {
                "ranked_hypotheses": [],
                "insufficient_evidence": True,
                "status": "failed",
            }

        await self._emit_sse(
            incident_id,
            "agent.started",
            {"investigation_run_id": run_id, "agent_name": "root_cause_agent"},
            actor="root_cause_agent",
        )

        # Build service name -> UUID lookup for affected_service_ids_json
        svc_id_map: dict[str, str] = {}
        for svc in topo.get("services") or []:
            if isinstance(svc, dict) and svc.get("name") and svc.get("id"):
                svc_id_map[str(svc["name"]).lower()] = str(svc["id"])

        started = time.perf_counter()
        rca_output, retry_count, token_usage = await self.root_cause_agent.run(
            incident_context=ctx,
            investigation_run_id=run_id,
            service_topology=topo,
            agent_outputs=agent_outputs,
            validated_evidence=validated_evidence,
            contradictions=contradictions,
            feedback_text=state.get("feedback_text"),
            prior_hypotheses=list(state.get("prior_hypotheses") or []),
            max_retries=self.max_retries,
            backoff_seconds=self.backoff_seconds,
        )
        latency_ms = max(1, int((time.perf_counter() - started) * 1000))

        # Note any failed specialists in RCA limitations
        failed_specialists = [
            o["agent_name"] for o in agent_outputs if o.get("status") == "failed"
        ]
        limitations = list(rca_output.limitations)
        for fs in failed_specialists:
            note = f"Specialist '{fs}' failed during investigation; findings incomplete."
            if note not in limitations:
                limitations.append(note)

        completed_specialists = [
            o for o in agent_outputs if o.get("status") == "completed" and o.get("agent_name") in ALL_SPECIALIST_AGENTS
        ]
        ev_by_id = {str(e["id"]): e for e in validated_evidence}

        scored_hypotheses: list[dict[str, Any]] = []
        for hyp in rca_output.hypotheses:
            sup_ev = [
                ev_by_id[eid]
                for eid in hyp.supporting_evidence_ids
                if eid in ev_by_id and not ev_by_id[eid].get("is_contradictory")
            ]
            con_ev = [
                ev_by_id[eid]
                for eid in hyp.contradicting_evidence_ids
                if eid in ev_by_id
            ]
            # Include any globally flagged contradictions that contradict this hypothesis's services
            for ev in validated_evidence:
                if ev.get("is_contradictory") and ev not in con_ev:
                    con_ev.append(ev)

            # Count how many completed specialists discovered at least 1 supporting evidence item for H
            agreeing_agents = {
                ev["discovered_by_agent"] for ev in sup_ev if ev.get("discovered_by_agent")
            }
            # Also count completed agents whose relevant_services overlap hyp.affected_services
            hyp_svcs_lower = {s.lower() for s in hyp.affected_services}
            for co in completed_specialists:
                co_svcs = {str(s).lower() for s in (co.get("relevant_services") or [])}
                if co.get("evidence_refs") and (co_svcs & hyp_svcs_lower):
                    agreeing_agents.add(str(co["agent_name"]))

            confidence, confidence_basis = HeuristicConfidenceScorer.score(
                hypothesis=hyp,
                supporting_evidence=sup_ev,
                contradicting_evidence=con_ev,
                agent_agreement_count=len(agreeing_agents),
                total_completed_agents=max(1, len(completed_specialists)),
            )

            # Policy 11.B: insufficient evidence caps confidence <= 0.20
            if len(validated_evidence) == 0:
                confidence = min(confidence, 0.20)

            affected_ids = [
                svc_id_map.get(s.lower(), s) for s in hyp.affected_services
            ]

            scored_hypotheses.append(
                {
                    "id": str(uuid4()),
                    "incident_id": incident_id,
                    "investigation_run_id": run_id,
                    "rank": hyp.rank,
                    "title": hyp.title,
                    "description": hyp.description,
                    "confidence": confidence,
                    "confidence_basis": confidence_basis,
                    "supporting_evidence_ids_json": [str(e["id"]) for e in sup_ev],
                    "contradicting_evidence_ids_json": [str(e["id"]) for e in con_ev],
                    "affected_service_ids_json": affected_ids,
                    "affected_services": hyp.affected_services,
                    "causal_chain": hyp.causal_chain,
                    "status": "proposed",
                }
            )

        # Ensure deterministic descending confidence ranking (1..N)
        scored_hypotheses.sort(key=lambda h: float(h["confidence"]), reverse=True)
        for idx, item in enumerate(scored_hypotheses, start=1):
            item["rank"] = idx

        rca_dict = rca_output.model_dump(mode="json")
        rca_dict["limitations"] = limitations
        rca_dict["status"] = "completed"
        rca_dict["latency_ms"] = latency_ms
        rca_dict["retry_count"] = retry_count
        rca_dict["token_usage_json"] = token_usage
        rca_dict["confidence"] = scored_hypotheses[0]["confidence"] if scored_hypotheses else rca_output.confidence

        await self._emit_sse(
            incident_id,
            "agent.completed",
            {
                "investigation_run_id": run_id,
                "agent_name": "root_cause_agent",
                "status": "completed",
                "confidence": float(rca_dict["confidence"]),
                "evidence_count": len(validated_evidence),
                "latency_ms": latency_ms,
            },
            actor="root_cause_agent",
        )

        return {
            "agent_outputs": [rca_dict],
            "ranked_hypotheses": scored_hypotheses,
            "insufficient_evidence": bool(rca_output.insufficient_evidence or len(validated_evidence) == 0),
        }

    async def persist_and_emit(self, state: InvestigationState) -> dict[str, Any]:
        """Persist investigation results via callback and emit final rca.generated SSE."""
        final_status = "failed" if state.get("status") == "failed" else "completed"
        incident_id = state["incident_id"]
        run_id = state["investigation_run_id"]
        hypotheses = list(state.get("ranked_hypotheses") or [])

        if self.persistence_callback is not None:
            await self.persistence_callback(
                state=state,
                final_status=final_status,
            )

        if final_status == "completed" and hypotheses:
            top = hypotheses[0]
            await self._emit_sse(
                incident_id,
                "rca.generated",
                {
                    "investigation_run_id": run_id,
                    "hypothesis_count": len(hypotheses),
                    "top_hypothesis_id": str(top["id"]),
                    "top_title": str(top["title"]),
                    "top_confidence": float(top["confidence"]),
                },
                actor="root_cause_agent",
            )

        return {"status": final_status}
