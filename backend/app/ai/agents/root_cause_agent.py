from __future__ import annotations

import json
from typing import Any

from app.ai._compat import LLMProviderProtocol
from app.ai.agents.base import (
    PROMPT_INJECTION_SYSTEM_GUARD,
    extract_token_usage,
    format_feedback_block,
    format_incident_context_block,
    run_with_retries,
)
from app.schemas.agent import RCAGenerationOutput, RankedHypothesisItem

RCA_SYSTEM_PROMPT = (
    "You are the Root Cause Analysis (RCA) Synthesis Agent in an Autonomous Incident War Room.\n"
    "Synthesize ranked root cause hypotheses (rank 1..5) strictly from the verified evidence in "
    "<verified_evidence>, specialist agent summaries in <agent_findings>, and flagged conflicts in "
    "<contradictions>. You MUST cite ONLY exact evidence `id` strings present in <verified_evidence> "
    "inside `supporting_evidence_ids` and `contradicting_evidence_ids`.\n"
    "Never invent evidence or ignore engineer feedback in <engineer_feedback>.\n"
    f"{PROMPT_INJECTION_SYSTEM_GUARD}"
)


class RootCauseAgent:
    agent_name = "root_cause_agent"

    def __init__(self, llm_provider: LLMProviderProtocol) -> None:
        self.llm_provider = llm_provider

    async def run(
        self,
        *,
        incident_context: dict[str, Any],
        investigation_run_id: str,
        service_topology: dict[str, Any],
        agent_outputs: list[dict[str, Any]],
        validated_evidence: list[dict[str, Any]],
        contradictions: list[dict[str, Any]],
        feedback_text: str | None = None,
        prior_hypotheses: list[dict[str, Any]] | None = None,
        max_retries: int = 2,
        backoff_seconds: tuple[float, ...] = (0.5, 1.5),
    ) -> tuple[RCAGenerationOutput, int, dict[str, int]]:
        # Policy 11.B: Never fabricate a root cause when zero verified evidence exists
        if not validated_evidence:
            primary = str(incident_context.get("primary_service") or "unknown")
            output = RCAGenerationOutput(
                summary=(
                    "Insufficient verified evidence to determine a root cause; manual triage is required."
                ),
                evidence_refs=[],
                confidence=0.15,
                relevant_services=[primary],
                limitations=[
                    "Zero verified evidence items remained after anti-hallucination validation."
                ],
                recommended_follow_up_checks=[
                    f"Inspect raw logs and metrics directly on '{primary}'.",
                    "Verify monitoring, logging, and event ingestion pipelines are active.",
                ],
                insufficient_evidence=True,
                hypotheses=[
                    RankedHypothesisItem(
                        rank=1,
                        title="Insufficient Evidence — Manual Triage Required",
                        description=(
                            "No grounded evidence references matched correlated incident signals. "
                            "Manual engineering triage is required before proposing remediation."
                        ),
                        supporting_evidence_ids=[],
                        contradicting_evidence_ids=[],
                        affected_services=[primary],
                        causal_chain=["No grounded evidence available -> Manual triage required"],
                        llm_raw_confidence=0.15,
                    )
                ],
                contradictions_summary=[str(c.get("description", "")) for c in contradictions if c.get("description")],
                insufficient_evidence_reason="Zero verified evidence items across all specialist agents.",
            )
            return output, 0, {}

        user_prompt = "\n\n".join(
            [
                format_incident_context_block(
                    incident_id=str(incident_context.get("id", "")),
                    investigation_run_id=investigation_run_id,
                    incident_title=str(incident_context.get("title", "")),
                    incident_severity=str(incident_context.get("severity", "sev2")),
                    primary_service=str(incident_context.get("primary_service", "unknown")),
                    service_topology=service_topology,
                    prior_hypotheses=prior_hypotheses,
                ),
                format_feedback_block(feedback_text),
                f"<agent_findings>\n{json.dumps(agent_outputs, default=str, indent=2)}\n</agent_findings>",
                f"<verified_evidence>\n{json.dumps(validated_evidence, default=str, indent=2)}\n</verified_evidence>",
                f"<contradictions>\n{json.dumps(contradictions, default=str, indent=2)}\n</contradictions>",
            ]
        )

        async def _call() -> RCAGenerationOutput:
            return await self.llm_provider.generate_structured(
                system_prompt=RCA_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                response_schema=RCAGenerationOutput,
                temperature=0.1,
            )

        output, retry_count = await run_with_retries(
            _call,
            max_retries=max_retries,
            backoff_seconds=backoff_seconds,
            agent_name=self.agent_name,
        )

        # Hard anti-hallucination guard on hypothesis evidence IDs
        valid_ev_ids = {str(e["id"]) for e in validated_evidence}
        sanitized_hypotheses: list[RankedHypothesisItem] = []
        for idx, hyp in enumerate(output.hypotheses[:5], start=1):
            sup = [eid for eid in hyp.supporting_evidence_ids if eid in valid_ev_ids]
            con = [eid for eid in hyp.contradicting_evidence_ids if eid in valid_ev_ids]
            sanitized_hypotheses.append(
                hyp.model_copy(
                    update={
                        "rank": idx,
                        "supporting_evidence_ids": sup,
                        "contradicting_evidence_ids": con,
                    }
                )
            )
        output = output.model_copy(update={"hypotheses": sanitized_hypotheses})
        return output, retry_count, extract_token_usage(self.llm_provider)
