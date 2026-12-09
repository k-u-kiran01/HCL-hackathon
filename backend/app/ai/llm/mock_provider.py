from __future__ import annotations

import json
import re
from typing import Any, TypeVar
from uuid import UUID

from pydantic import BaseModel

from app.ai.llm.base import BaseLLMProvider
from app.schemas.agent import (
    AgentFindingOutput,
    AnomalousMetricItem,
    DeploymentCorrelationItem,
    DismissedRedHerringItem,
    ErrorClusterItem,
    EvidenceReference,
    KnowledgeRetrievalAgentOutput,
    KnowledgeRetrievalStructuredDetails,
    LogAnalysisAgentOutput,
    LogAnalysisStructuredDetails,
    MatchedArticleItem,
    MonitoringAgentOutput,
    MonitoringStructuredDetails,
    RCAGenerationOutput,
    RankedHypothesisItem,
    SecurityAgentOutput,
    SecurityStructuredDetails,
)

SchemaT = TypeVar("SchemaT", bound=BaseModel)


def _extract_xml_json(text: str, tag: str, default: Any) -> Any:
    pattern = rf"<{tag}>\s*(.*?)\s*</{tag}>"
    match = re.search(pattern, text, flags=re.DOTALL)
    if not match:
        return default
    raw = match.group(1).strip()
    if not raw:
        return default
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return default


def _extract_xml_text(text: str, tag: str) -> str:
    pattern = rf"<{tag}>\s*(.*?)\s*</{tag}>"
    match = re.search(pattern, text, flags=re.DOTALL)
    return match.group(1).strip() if match else ""


def _safe_uuid(value: Any) -> UUID | None:
    if not value:
        return None
    try:
        return UUID(str(value))
    except (ValueError, TypeError):
        return None


def _map_event_source_type(source_type: str) -> str:
    mapping = {
        "metric": "metric",
        "log": "log",
        "alert": "alert",
        "deployment": "deployment",
        "security": "security",
        "trace": "log",
    }
    return mapping.get(source_type, "alert")


class MockLLMProvider(BaseLLMProvider):
    """Deterministic, scenario-aware structured-output LLM mock for offline runs & CI."""

    provider_name = "mock"

    def __init__(self, model: str = "mock-deterministic-v1", api_key: str = "") -> None:
        super().__init__(model=model, api_key=api_key)

    async def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[SchemaT],
        temperature: float = 0.1,
    ) -> SchemaT:
        self.last_token_usage = {
            "input_tokens": max(1, len(user_prompt) // 4),
            "output_tokens": 180,
            "total_tokens": max(1, len(user_prompt) // 4) + 180,
        }

        if response_schema is MonitoringAgentOutput:
            result: BaseModel = self._build_monitoring(user_prompt)
        elif response_schema is LogAnalysisAgentOutput:
            result = self._build_log_analysis(user_prompt)
        elif response_schema is SecurityAgentOutput:
            result = self._build_security(user_prompt)
        elif response_schema is KnowledgeRetrievalAgentOutput:
            result = self._build_knowledge(user_prompt)
        elif response_schema is RCAGenerationOutput:
            result = self._build_rca(user_prompt)
        else:
            result = self._build_generic(response_schema, user_prompt)

        return response_schema.model_validate(result.model_dump())

    def _build_monitoring(self, user_prompt: str) -> MonitoringAgentOutput:
        events: list[dict[str, Any]] = _extract_xml_json(user_prompt, "untrusted_telemetry", [])
        context: dict[str, Any] = _extract_xml_json(user_prompt, "incident_context", {})
        feedback = _extract_xml_text(user_prompt, "engineer_feedback")

        metric_deploy_events = [
            e
            for e in events
            if e.get("source_type") in ("metric", "deployment", "alert")
            and not self._is_known_distractor(e)
        ]

        if not events:
            return MonitoringAgentOutput(
                summary="Insufficient telemetry events available to evaluate service metrics or deployments.",
                evidence_refs=[],
                confidence=0.1,
                relevant_services=[context.get("primary_service", "unknown")],
                limitations=["No telemetry events provided to MonitoringAgent."],
                recommended_follow_up_checks=["Verify Prometheus / deployment webhook ingestion."],
                insufficient_evidence=True,
                structured_details=MonitoringStructuredDetails(),
            )

        evidence_refs: list[EvidenceReference] = []
        anomalous_metrics: list[AnomalousMetricItem] = []
        deploy_corrs: list[DeploymentCorrelationItem] = []
        services: set[str] = set()

        for ev in metric_deploy_events[:6]:
            svc = str(ev.get("service_name") or context.get("primary_service") or "unknown")
            services.add(svc)
            payload = ev.get("payload_json") or {}
            stype = ev.get("source_type", "metric")
            rel_score = 0.92 if stype in ("deployment", "metric") else 0.85

            if stype == "deployment" or ev.get("deployment_id"):
                deploy_corrs.append(
                    DeploymentCorrelationItem(
                        deployment_id=str(ev.get("deployment_id") or ev.get("event_type") or "unknown-deploy"),
                        service=svc,
                        seconds_before_spike=45,
                    )
                )

            if "active_connections" in payload:
                anomalous_metrics.append(
                    AnomalousMetricItem(
                        service=svc,
                        metric="db_active_connections",
                        baseline=float(payload.get("baseline_connections", 12)),
                        observed=float(payload.get("active_connections", 50)),
                        delta_pct=316.7,
                    )
                )
            elif "p99_latency_ms" in payload:
                anomalous_metrics.append(
                    AnomalousMetricItem(
                        service=svc,
                        metric="p99_latency_ms",
                        baseline=float(payload.get("baseline_p99_ms", 180)),
                        observed=float(payload.get("p99_latency_ms", 11800)),
                        delta_pct=6455.6,
                    )
                )
            elif "memory_pct" in payload or "rss_pct" in payload:
                obs = float(payload.get("memory_pct") or payload.get("rss_pct") or 97.0)
                anomalous_metrics.append(
                    AnomalousMetricItem(
                        service=svc,
                        metric="memory_utilization_pct",
                        baseline=45.0,
                        observed=obs,
                        delta_pct=round(((obs - 45.0) / 45.0) * 100.0, 1),
                    )
                )
            elif "cpu_pct" in payload:
                obs = float(payload.get("cpu_pct", 96.0))
                anomalous_metrics.append(
                    AnomalousMetricItem(
                        service=svc,
                        metric="cpu_utilization_pct",
                        baseline=25.0,
                        observed=obs,
                        delta_pct=round(((obs - 25.0) / 25.0) * 100.0, 1),
                    )
                )

            evidence_refs.append(
                EvidenceReference(
                    source_type=_map_event_source_type(stype),  # type: ignore[arg-type]
                    source_ref_id=str(ev["id"]),
                    raw_artifact_id=_safe_uuid(ev.get("raw_artifact_id")),
                    title=f"[{svc}] {ev.get('event_type', 'metric_anomaly')}"[:300],
                    excerpt=str(ev.get("message", ""))[:2000],
                    relevance_score=rel_score,
                    is_contradictory=False,
                    metadata={"service_name": svc, "deployment_id": ev.get("deployment_id")},
                )
            )

        # Also surface any distractor with low score so contradiction detector can evaluate it
        for ev in events:
            if self._is_known_distractor(ev):
                svc = str(ev.get("service_name", "unknown"))
                evidence_refs.append(
                    EvidenceReference(
                        source_type=_map_event_source_type(ev.get("source_type", "metric")),  # type: ignore[arg-type]
                        source_ref_id=str(ev["id"]),
                        raw_artifact_id=_safe_uuid(ev.get("raw_artifact_id")),
                        title=f"[Distractor check: {svc}] {ev.get('event_type', 'minor_signal')}"[:300],
                        excerpt=str(ev.get("message", ""))[:2000],
                        relevance_score=0.22,
                        is_contradictory=True,
                        metadata={"service_name": svc, "distractor_candidate": True},
                    )
                )

        if not evidence_refs:
            first = events[0]
            svc = str(first.get("service_name") or context.get("primary_service") or "unknown")
            services.add(svc)
            evidence_refs.append(
                EvidenceReference(
                    source_type=_map_event_source_type(first.get("source_type", "alert")),  # type: ignore[arg-type]
                    source_ref_id=str(first["id"]),
                    raw_artifact_id=_safe_uuid(first.get("raw_artifact_id")),
                    title=f"[{svc}] {first.get('event_type', 'signal')}"[:300],
                    excerpt=str(first.get("message", ""))[:2000],
                    relevance_score=0.65,
                    metadata={"service_name": svc},
                )
            )

        fb_note = f" Re-evaluated with engineer feedback: {feedback[:120]}" if feedback else ""
        primary = context.get("primary_service") or (sorted(services)[0] if services else "unknown")
        summary = (
            f"Monitoring analysis identified resource/latency saturation centered on {primary} "
            f"across {len(evidence_refs)} signal(s).{fb_note}"
        )

        return MonitoringAgentOutput(
            summary=summary[:2000],
            evidence_refs=evidence_refs,
            confidence=0.88 if metric_deploy_events else 0.55,
            relevant_services=sorted(services) if services else [primary],
            limitations=[] if metric_deploy_events else ["No explicit metric or deployment events found."],
            recommended_follow_up_checks=[
                f"Inspect live container saturation and recent config/deploy history for {primary}."
            ],
            insufficient_evidence=False,
            structured_details=MonitoringStructuredDetails(
                anomalous_metrics=anomalous_metrics,
                deployment_correlations=deploy_corrs,
            ),
        )

    def _build_log_analysis(self, user_prompt: str) -> LogAnalysisAgentOutput:
        events: list[dict[str, Any]] = _extract_xml_json(user_prompt, "untrusted_telemetry", [])
        context: dict[str, Any] = _extract_xml_json(user_prompt, "incident_context", {})
        feedback = _extract_xml_text(user_prompt, "engineer_feedback")

        if not events:
            return LogAnalysisAgentOutput(
                summary="Insufficient log or trace events to cluster error signatures.",
                evidence_refs=[],
                confidence=0.1,
                relevant_services=[context.get("primary_service", "unknown")],
                limitations=["No log/trace events provided to LogAnalysisAgent."],
                recommended_follow_up_checks=["Verify Loki/application log forwarding."],
                insufficient_evidence=True,
                structured_details=LogAnalysisStructuredDetails(),
            )

        evidence_refs: list[EvidenceReference] = []
        clusters: dict[str, ErrorClusterItem] = {}
        red_herrings: list[DismissedRedHerringItem] = []
        services: set[str] = set()

        for ev in events:
            svc = str(ev.get("service_name") or context.get("primary_service") or "unknown")
            if self._is_known_distractor(ev):
                red_herrings.append(
                    DismissedRedHerringItem(
                        event_id=str(ev["id"]),
                        reason=f"Unrelated low-impact distractor on {svc}: {ev.get('event_type', 'noise')}",
                    )
                )
                continue

            if ev.get("source_type") in ("log", "alert", "trace") or ev.get("error_signature"):
                services.add(svc)
                sig = str(ev.get("error_signature") or ev.get("event_type") or "ErrorEvent")
                if sig not in clusters:
                    clusters[sig] = ErrorClusterItem(
                        signature=sig,
                        count=1,
                        first_seen=str(ev.get("occurred_at", "")),
                        sample_trace_id=ev.get("trace_id"),
                    )
                else:
                    clusters[sig].count += 1

                evidence_refs.append(
                    EvidenceReference(
                        source_type=_map_event_source_type(ev.get("source_type", "log")),  # type: ignore[arg-type]
                        source_ref_id=str(ev["id"]),
                        raw_artifact_id=_safe_uuid(ev.get("raw_artifact_id")),
                        title=f"[{svc}] {sig}"[:300],
                        excerpt=str(ev.get("message", ""))[:2000],
                        relevance_score=0.9 if ev.get("error_signature") else 0.78,
                        is_contradictory=False,
                        metadata={"service_name": svc, "trace_id": ev.get("trace_id")},
                    )
                )

        if not evidence_refs and events:
            fallback_ev = events[0]
            svc = str(fallback_ev.get("service_name") or context.get("primary_service") or "unknown")
            services.add(svc)
            evidence_refs.append(
                EvidenceReference(
                    source_type=_map_event_source_type(fallback_ev.get("source_type", "log")),  # type: ignore[arg-type]
                    source_ref_id=str(fallback_ev["id"]),
                    raw_artifact_id=_safe_uuid(fallback_ev.get("raw_artifact_id")),
                    title=f"[{svc}] {fallback_ev.get('event_type', 'event')}"[:300],
                    excerpt=str(fallback_ev.get("message", ""))[:2000],
                    relevance_score=0.65,
                    metadata={"service_name": svc},
                )
            )

        fb_note = f" Feedback applied: {feedback[:100]}" if feedback else ""
        top_sig = next(iter(clusters.keys()), "runtime errors")
        summary = (
            f"Log analysis clustered {len(clusters)} primary error signature(s) led by '{top_sig}' "
            f"and dismissed {len(red_herrings)} distractor event(s).{fb_note}"
        )

        return LogAnalysisAgentOutput(
            summary=summary[:2000],
            evidence_refs=evidence_refs[:8],
            confidence=0.87 if clusters else 0.6,
            relevant_services=sorted(services) if services else [context.get("primary_service", "unknown")],
            limitations=[] if clusters else ["No structured error_signature fields in logs."],
            recommended_follow_up_checks=["Correlate sample trace IDs across downstream service logs."],
            insufficient_evidence=False,
            structured_details=LogAnalysisStructuredDetails(
                error_clusters=list(clusters.values()),
                red_herrings_dismissed=red_herrings,
            ),
        )

    def _build_security(self, user_prompt: str) -> SecurityAgentOutput:
        events: list[dict[str, Any]] = _extract_xml_json(user_prompt, "untrusted_telemetry", [])
        context: dict[str, Any] = _extract_xml_json(user_prompt, "incident_context", {})
        feedback = _extract_xml_text(user_prompt, "engineer_feedback")

        if not events:
            return SecurityAgentOutput(
                summary="Insufficient security telemetry to assess authentication or WAF anomalies.",
                evidence_refs=[],
                confidence=0.1,
                relevant_services=[context.get("primary_service", "unknown")],
                limitations=["No events available for SecurityAgent."],
                recommended_follow_up_checks=["Check WAF and auth-service audit logs."],
                insufficient_evidence=True,
                structured_details=SecurityStructuredDetails(threat_detected=False),
            )

        sec_events = [
            e
            for e in events
            if e.get("source_type") == "security"
            or "auth" in str(e.get("service_name", "")).lower()
            or "brute" in str(e.get("event_type", "")).lower()
            or "waf" in str(e.get("source_system", "")).lower()
        ]

        if sec_events:
            refs: list[EvidenceReference] = []
            cidrs: list[str] = []
            endpoints: list[str] = []
            auth_ratio: float | None = None
            services: set[str] = set()

            for ev in sec_events[:5]:
                svc = str(ev.get("service_name") or "auth-service")
                services.add(svc)
                payload = ev.get("payload_json") or {}
                if payload.get("source_cidr") and str(payload["source_cidr"]) not in cidrs:
                    cidrs.append(str(payload["source_cidr"]))
                if "198.51.100.0/24" in str(ev.get("message", "")) and "198.51.100.0/24" not in cidrs:
                    cidrs.append("198.51.100.0/24")
                if payload.get("endpoint") and str(payload["endpoint"]) not in endpoints:
                    endpoints.append(str(payload["endpoint"]))
                if "/oauth/token" in str(ev.get("message", "")) and "/oauth/token" not in endpoints:
                    endpoints.append("/oauth/token")
                if "failure_ratio" in payload:
                    auth_ratio = float(payload["failure_ratio"])
                elif "99.1%" in str(ev.get("message", "")):
                    auth_ratio = 0.991

                refs.append(
                    EvidenceReference(
                        source_type="security",
                        source_ref_id=str(ev["id"]),
                        raw_artifact_id=_safe_uuid(ev.get("raw_artifact_id")),
                        title=f"[{svc}] {ev.get('event_type', 'security_anomaly')}"[:300],
                        excerpt=str(ev.get("message", ""))[:2000],
                        relevance_score=0.94,
                        is_contradictory=False,
                        metadata={"service_name": svc, "cidrs": cidrs},
                    )
                )

            return SecurityAgentOutput(
                summary=(
                    f"Active security threat detected targeting {', '.join(sorted(services))}: "
                    f"credential-stuffing / auth abuse from {', '.join(cidrs or ['suspicious source'])}"
                    + (f" ({feedback[:80]})" if feedback else "")
                )[:2000],
                evidence_refs=refs,
                confidence=0.91,
                relevant_services=sorted(services),
                limitations=[],
                recommended_follow_up_checks=["Verify WAF IP block list and auth rate limits."],
                insufficient_evidence=False,
                structured_details=SecurityStructuredDetails(
                    threat_detected=True,
                    attack_vector="credential_stuffing",
                    suspicious_cidrs=cidrs,
                    auth_failure_ratio=auth_ratio,
                    affected_endpoints=endpoints or ["/oauth/token"],
                ),
            )

        # No security threat detected — explicitly report threat_detected=False
        # Check if there is a low-grade unrelated security/CDN event to mark contradictory if present
        refs = []
        for ev in events:
            if "404" in str(ev.get("message", "")) or self._is_known_distractor(ev):
                refs.append(
                    EvidenceReference(
                        source_type=_map_event_source_type(ev.get("source_type", "alert")),  # type: ignore[arg-type]
                        source_ref_id=str(ev["id"]),
                        raw_artifact_id=_safe_uuid(ev.get("raw_artifact_id")),
                        title=f"No security exploit in {ev.get('service_name', 'service')}"[:300],
                        excerpt=str(ev.get("message", ""))[:2000],
                        relevance_score=0.25,
                        is_contradictory=True,
                        metadata={"threat_detected": False},
                    )
                )
        return SecurityAgentOutput(
            summary="No malicious security intrusion, WAF bypass, or authentication abuse detected in correlated events.",
            evidence_refs=refs[:2],
            confidence=0.82,
            relevant_services=[context.get("primary_service", "unknown")],
            limitations=["No WAF/auth security events present in incident window."],
            recommended_follow_up_checks=[],
            insufficient_evidence=False,
            structured_details=SecurityStructuredDetails(
                threat_detected=False,
                attack_vector=None,
                suspicious_cidrs=[],
                auth_failure_ratio=None,
                affected_endpoints=[],
            ),
        )

    def _build_knowledge(self, user_prompt: str) -> KnowledgeRetrievalAgentOutput:
        matches: list[dict[str, Any]] = _extract_xml_json(user_prompt, "rag_matches", [])
        rag_error = _extract_xml_text(user_prompt, "rag_error")
        context: dict[str, Any] = _extract_xml_json(user_prompt, "incident_context", {})

        if not matches:
            limitations = [rag_error] if rag_error else ["No matching historical knowledge articles found in ChromaDB."]
            return KnowledgeRetrievalAgentOutput(
                summary="No matching historical postmortems or service runbooks were retrieved for this incident.",
                evidence_refs=[],
                confidence=0.35,
                relevant_services=[context.get("primary_service", "unknown")],
                limitations=limitations,
                recommended_follow_up_checks=["Document resolution in a postmortem after recovery."],
                insufficient_evidence=False,
                structured_details=KnowledgeRetrievalStructuredDetails(matched_articles=[]),
            )

        refs: list[EvidenceReference] = []
        matched_items: list[MatchedArticleItem] = []
        services: set[str] = set()

        for item in matches[:4]:
            art_id = str(item.get("article_id") or item.get("id") or "")
            if not art_id:
                continue
            title = str(item.get("title") or "Historical Knowledge Article")[:300]
            sim_score = float(item.get("similarity_score", 0.75))
            rerank_score = float(item.get("rerank_score", sim_score))
            resolution = str(item.get("resolution_summary") or item.get("prior_resolution") or item.get("document") or "")
            for svc in item.get("affected_services", []) or []:
                services.add(str(svc))

            matched_items.append(
                MatchedArticleItem(
                    article_id=art_id,
                    title=title,
                    similarity_score=round(sim_score, 3),
                    rerank_score=round(rerank_score, 3),
                    prior_resolution=resolution[:500],
                )
            )
            refs.append(
                EvidenceReference(
                    source_type="knowledge_article",
                    source_ref_id=art_id,
                    raw_artifact_id=_safe_uuid(item.get("raw_artifact_id")),
                    title=title,
                    excerpt=(
                        f"Prior RCA: {item.get('root_cause_summary', '')} | "
                        f"Prior Resolution: {resolution}"
                    )[:2000],
                    relevance_score=round(min(1.0, max(0.0, rerank_score)), 3),
                    is_contradictory=False,
                    metadata={"similarity_score": sim_score, "rerank_score": rerank_score},
                )
            )

        top_title = matched_items[0].title if matched_items else "historical incident"
        return KnowledgeRetrievalAgentOutput(
            summary=f"Retrieved {len(matched_items)} relevant historical knowledge article(s), led by '{top_title}'.",
            evidence_refs=refs,
            confidence=round(min(0.95, 0.55 + 0.35 * (matched_items[0].rerank_score if matched_items else 0.0)), 3),
            relevant_services=sorted(services) or [context.get("primary_service", "unknown")],
            limitations=[rag_error] if rag_error else [],
            recommended_follow_up_checks=["Compare current deployment/symptoms against matched prior resolution."],
            insufficient_evidence=False,
            structured_details=KnowledgeRetrievalStructuredDetails(matched_articles=matched_items),
        )

    def _build_rca(self, user_prompt: str) -> RCAGenerationOutput:
        evidence_list: list[dict[str, Any]] = _extract_xml_json(user_prompt, "verified_evidence", [])
        agent_findings: list[dict[str, Any]] = _extract_xml_json(user_prompt, "agent_findings", [])
        contradictions: list[dict[str, Any]] = _extract_xml_json(user_prompt, "contradictions", [])
        context: dict[str, Any] = _extract_xml_json(user_prompt, "incident_context", {})
        feedback = _extract_xml_text(user_prompt, "engineer_feedback")

        if not evidence_list:
            return RCAGenerationOutput(
                summary="Insufficient verified evidence to establish a root cause hypothesis; manual triage required.",
                evidence_refs=[],
                confidence=0.15,
                relevant_services=[context.get("primary_service", "unknown")],
                limitations=["Zero verified evidence items remained after anti-hallucination grounding validation."],
                recommended_follow_up_checks=[
                    "Inspect raw service logs and Prometheus dashboards manually.",
                    "Confirm telemetry ingestion pipelines are healthy.",
                ],
                insufficient_evidence=True,
                hypotheses=[
                    RankedHypothesisItem(
                        rank=1,
                        title="Insufficient Evidence — Manual Triage Required",
                        description=(
                            "No verified evidence items from the correlated incident events passed grounding checks. "
                            "Automated RCA cannot safely determine a root cause."
                        ),
                        supporting_evidence_ids=[],
                        contradicting_evidence_ids=[],
                        affected_services=[context.get("primary_service", "unknown")],
                        causal_chain=["Insufficient verified telemetry -> Manual triage required"],
                        llm_raw_confidence=0.15,
                    )
                ],
                contradictions_summary=[],
                insufficient_evidence_reason="Zero grounded evidence items available after validation.",
            )

        supporting_ids = [str(e["id"]) for e in evidence_list if not e.get("is_contradictory")]
        contra_ids = [str(e["id"]) for e in evidence_list if e.get("is_contradictory")]
        if not supporting_ids:
            supporting_ids = [str(evidence_list[0]["id"])]

        combined_text = json.dumps(
            {
                "title": context.get("incident_title", ""),
                "primary_service": context.get("primary_service", ""),
                "evidence": evidence_list,
                "findings": [
                    {
                        "agent_name": f.get("agent_name"),
                        "summary": f.get("summary"),
                        "structured_details": f.get("structured_details"),
                    }
                    for f in agent_findings
                ],
                "feedback": feedback,
            }
        ).lower()
        primary = str(context.get("primary_service") or "unknown")

        # Scenario-aware synthesis grounded strictly in verified evidence IDs
        if (
            primary == "auth-service"
            or "198.51.100.0/24" in combined_text
            or "bruteforce" in combined_text
            or "oauth/token" in combined_text
        ):
            h1_title = "Coordinated Credential-Stuffing Attack Saturating auth-service"
            h1_desc = (
                "Automated credential-stuffing traffic from 198.51.100.0/24 targeting /oauth/token "
                "caused ~99% auth failure ratio, exhausting bcrypt CPU on auth-service and causing 401/429s at api-gateway."
            )
            affected = ["auth-service", "api-gateway"]
            chain = [
                "Rotating requests from 198.51.100.0/24 hit /oauth/token",
                "auth-service bcrypt verification saturates CPU at 96%",
                "api-gateway experiences 401/429 latency and failure cascade",
            ]
            h2_title = "Legitimate Traffic Surge Overwhelming auth-service"
            h2_desc = "Alternative hypothesis of organic login spike, weakened by 99.1% failure ratio and single CIDR origin."
        elif (
            primary == "inventory-service"
            or "oomkilled" in combined_text
            or "cfg-inv-cache-ttl-9999" in combined_text
        ):
            h1_title = "Inventory Service Memory Leak from Disabled Cache Eviction (cfg-inv-cache-ttl-9999)"
            h1_desc = (
                "Config change cfg-inv-cache-ttl-9999 on inventory-service disabled LRU eviction, causing RSS heap "
                "to climb to 97%+ and triggering Kubernetes OOMKilled (exit 137) crash loops."
            )
            affected = ["inventory-service"]
            chain = [
                "Config change cfg-inv-cache-ttl-9999 applied to inventory-service",
                "In-memory SKU cache grows unbounded to 97% RSS",
                "Kubernetes terminates pod with OOMKilled exit 137",
            ]
            h2_title = "Redis Cache Outage Triggering Memory Backpressure"
            h2_desc = "Secondary hypothesis attributing memory pressure to redis-cache reconnects (low-severity distractor)."
        elif (
            primary == "order-service"
            or "payment-gateway-proxy" in combined_text
            or "threadpoolexhausted" in combined_text
        ):
            h1_title = "Cascading Thread Pool Exhaustion from payment-gateway-proxy Latency Storm"
            h1_desc = (
                "Upstream p99 latency spike (180ms -> 11,800ms) on payment-gateway-proxy without an active circuit breaker "
                "blocked order-service worker threads (ThreadPoolExhausted), cascading 503s to api-gateway."
            )
            affected = ["payment-gateway-proxy", "order-service", "api-gateway"]
            chain = [
                "payment-gateway-proxy upstream latency spikes to 11.8s",
                "order-service worker threads block waiting on synchronous HTTP calls",
                "api-gateway returns 503 Service Unavailable on /orders",
            ]
            h2_title = "analytics-worker Nightly Backup CPU Contention"
            h2_desc = "Alternative hypothesis linking analytics-worker CPU blip, contradicted by zero service dependency edge."
        elif (
            primary == "checkout-service"
            or "queuepoollimitreached" in combined_text
            or "dep-checkout-v2" in combined_text
            or "orders-db" in combined_text
        ):
            h1_title = "Database Connection Pool Exhaustion Following checkout-service Deployment"
            h1_desc = (
                "Recent deployment to checkout-service introduced an unclosed database session leak, exhausting the "
                "orders-db connection pool (50/50 active connections, SQLAlchemyTimeoutError:QueuePoolLimitReached) and causing 504s at api-gateway."
            )
            if feedback:
                h1_desc += f" Incorporates engineer feedback: {feedback}"
            affected = ["checkout-service", "orders-db", "api-gateway"]
            chain = [
                "Deployment to checkout-service introduces unclosed DB session leak",
                "orders-db connection pool reaches 50/50 saturation with queued waiters",
                "checkout-service throws QueuePoolLimitReached and api-gateway serves 504s",
            ]
            h2_title = "Transient Database Lock Contention Independent of Deployment"
            h2_desc = "Alternative hypothesis of transient orders-db lock spike without code regression."
        else:
            h1_title = f"Service Degradation on {primary}"
            h1_desc = f"Correlated telemetry indicates an active degradation impacting {primary}."
            if feedback:
                h1_desc += f" Reinvestigated with feedback: {feedback}"
            affected = [primary]
            chain = [f"Anomalous signals detected on {primary}", "Downstream error propagation"]
            h2_title = f"Upstream Dependency Latency Impacting {primary}"
            h2_desc = f"Alternative hypothesis that an upstream dependency caused errors on {primary}."

        hypotheses = [
            RankedHypothesisItem(
                rank=1,
                title=h1_title[:300],
                description=h1_desc,
                supporting_evidence_ids=supporting_ids,
                contradicting_evidence_ids=contra_ids,
                affected_services=affected,
                causal_chain=chain,
                llm_raw_confidence=0.89 if len(supporting_ids) >= 2 else 0.65,
            ),
            RankedHypothesisItem(
                rank=2,
                title=h2_title[:300],
                description=h2_desc,
                supporting_evidence_ids=supporting_ids[:1],
                contradicting_evidence_ids=contra_ids,
                affected_services=affected[:1],
                causal_chain=chain[:1],
                llm_raw_confidence=0.38,
            ),
        ]

        contra_summary = [str(c.get("description", "")) for c in contradictions if c.get("description")]
        return RCAGenerationOutput(
            summary=f"Synthesized {len(hypotheses)} ranked root cause hypotheses; top hypothesis: {h1_title}."[:2000],
            evidence_refs=[],
            confidence=hypotheses[0].llm_raw_confidence,
            relevant_services=affected,
            limitations=[],
            recommended_follow_up_checks=["Proceed to remediation proposal and human approval."],
            insufficient_evidence=False,
            hypotheses=hypotheses,
            contradictions_summary=contra_summary,
            insufficient_evidence_reason=None,
        )

    def _build_generic(self, response_schema: type[SchemaT], user_prompt: str) -> BaseModel:
        if issubclass(response_schema, AgentFindingOutput):
            return response_schema(
                agent_name="remediation_agent",
                summary="Mock structured response generated for generic AgentFindingOutput schema.",
                evidence_refs=[],
                confidence=0.75,
                relevant_services=[],
                limitations=["Generated by MockLLMProvider."],
                recommended_follow_up_checks=[],
            )
        return response_schema.model_validate({})

    @staticmethod
    def _is_known_distractor(ev: dict[str, Any]) -> bool:
        svc = str(ev.get("service_name", "")).lower()
        msg = str(ev.get("message", "")).lower()
        etype = str(ev.get("event_type", "")).lower()
        if svc == "catalog-service" and ("404" in msg or "cdn" in msg or "marketing" in msg or "200 ok" in msg):
            return True
        if svc == "analytics-worker" and ("backup" in msg or "nightly" in msg):
            return True
        if svc == "redis-cache" and ("reconnect" in msg or str(ev.get("severity", "")).lower() == "sev4"):
            return True
        if "distractor" in etype:
            return True
        return False
