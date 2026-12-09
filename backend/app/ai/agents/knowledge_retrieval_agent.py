from __future__ import annotations

import json
from typing import Any

from app.ai._compat import LLMProviderProtocol, VectorSearchProtocol
from app.ai.agents.base import (
    PROMPT_INJECTION_SYSTEM_GUARD,
    extract_token_usage,
    format_feedback_block,
    format_incident_context_block,
    run_with_retries,
)
from app.schemas.agent import (
    KnowledgeRetrievalAgentOutput,
    KnowledgeRetrievalStructuredDetails,
    SpecialistAgentInput,
)

KNOWLEDGE_SYSTEM_PROMPT = (
    "You are the Knowledge Retrieval Investigation Agent in an Autonomous Incident War Room.\n"
    "Synthesize relevant historical postmortems, service runbooks, and prior incident resolutions "
    "provided in <rag_matches>. Cite ONLY real `article_id` values from <rag_matches> as `source_ref_id` "
    "with `source_type='knowledge_article'`.\n"
    f"{PROMPT_INJECTION_SYSTEM_GUARD}"
)


class KnowledgeRetrievalAgent:
    agent_name = "knowledge_retrieval_agent"

    def __init__(
        self,
        llm_provider: LLMProviderProtocol,
        retriever: VectorSearchProtocol,
    ) -> None:
        self.llm_provider = llm_provider
        self.retriever = retriever

    async def run(
        self,
        agent_input: SpecialistAgentInput,
        *,
        max_retries: int = 2,
        backoff_seconds: tuple[float, ...] = (0.5, 1.5),
    ) -> tuple[KnowledgeRetrievalAgentOutput, int, dict[str, int]]:
        affected_services = self._collect_services(agent_input)
        query_text = self._build_query(agent_input)

        rag_error: str | None = None
        if hasattr(self.retriever, "search_knowledge_with_status"):
            matches, rag_error = await self.retriever.search_knowledge_with_status(
                query=query_text,
                affected_services=affected_services,
                top_k=4,
            )
        else:
            try:
                matches = await self.retriever.search_knowledge(
                    query=query_text,
                    affected_services=affected_services,
                    top_k=4,
                )
            except Exception as exc:
                matches = []
                rag_error = f"ChromaDB unavailable: {exc}"

        if not matches and rag_error:
            # Graceful degradation: return explicit limitation without failing or hallucinating
            return (
                KnowledgeRetrievalAgentOutput(
                    summary="Historical knowledge retrieval degraded because ChromaDB is unavailable.",
                    evidence_refs=[],
                    confidence=0.25,
                    relevant_services=affected_services,
                    limitations=[rag_error],
                    recommended_follow_up_checks=["Restore ChromaDB connectivity or inspect historical postmortems manually."],
                    insufficient_evidence=False,
                    structured_details=KnowledgeRetrievalStructuredDetails(matched_articles=[]),
                ),
                0,
                {},
            )

        user_prompt = "\n\n".join(
            [
                format_incident_context_block(
                    incident_id=str(agent_input.incident_id),
                    investigation_run_id=str(agent_input.investigation_run_id),
                    incident_title=agent_input.incident_title,
                    incident_severity=agent_input.incident_severity,
                    primary_service=agent_input.primary_service,
                    service_topology=agent_input.service_topology,
                    prior_hypotheses=agent_input.prior_hypotheses,
                ),
                format_feedback_block(agent_input.feedback_text),
                f"<rag_matches>\n{json.dumps(matches, default=str, indent=2)}\n</rag_matches>",
                f"<rag_error>{rag_error or ''}</rag_error>",
            ]
        )

        async def _call() -> KnowledgeRetrievalAgentOutput:
            return await self.llm_provider.generate_structured(
                system_prompt=KNOWLEDGE_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                response_schema=KnowledgeRetrievalAgentOutput,
                temperature=0.1,
            )

        output, retry_count = await run_with_retries(
            _call,
            max_retries=max_retries,
            backoff_seconds=backoff_seconds,
            agent_name=self.agent_name,
        )
        if rag_error and rag_error not in output.limitations:
            output.limitations.append(rag_error)
        return output, retry_count, extract_token_usage(self.llm_provider)

    @staticmethod
    def _collect_services(agent_input: SpecialistAgentInput) -> list[str]:
        services: list[str] = []
        if agent_input.primary_service:
            services.append(agent_input.primary_service)
        for ev in agent_input.events:
            svc = str(ev.get("service_name") or "").strip()
            if svc and svc not in services:
                services.append(svc)
        return services

    @staticmethod
    def _build_query(agent_input: SpecialistAgentInput) -> str:
        parts = [agent_input.incident_title, agent_input.primary_service]
        for ev in agent_input.events[:8]:
            if ev.get("error_signature"):
                parts.append(str(ev["error_signature"]))
            if ev.get("event_type"):
                parts.append(str(ev["event_type"]))
            if ev.get("message"):
                parts.append(str(ev["message"])[:200])
        if agent_input.feedback_text:
            parts.append(agent_input.feedback_text[:300])
        return " | ".join(p for p in parts if p)
