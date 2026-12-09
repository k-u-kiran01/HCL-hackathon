from __future__ import annotations

from app.ai._compat import LLMProviderProtocol
from app.ai.agents.base import (
    PROMPT_INJECTION_SYSTEM_GUARD,
    extract_token_usage,
    format_feedback_block,
    format_incident_context_block,
    format_untrusted_telemetry_block,
    run_with_retries,
)
from app.schemas.agent import SecurityAgentOutput, SpecialistAgentInput

SECURITY_SYSTEM_PROMPT = (
    "You are the Security Investigation Agent in an Autonomous Incident War Room.\n"
    "Inspect WAF alerts, authentication failure spikes, suspicious source CIDRs, and endpoint abuse. "
    "If no security threat exists, set `threat_detected=false` honestly without fabricating threats.\n"
    "Cite ONLY real event UUIDs from `id` inside <untrusted_telemetry> as `source_ref_id`.\n"
    f"{PROMPT_INJECTION_SYSTEM_GUARD}"
)


class SecurityAgent:
    agent_name = "security_agent"

    def __init__(self, llm_provider: LLMProviderProtocol) -> None:
        self.llm_provider = llm_provider

    async def run(
        self,
        agent_input: SpecialistAgentInput,
        *,
        max_retries: int = 2,
        backoff_seconds: tuple[float, ...] = (0.5, 1.5),
    ) -> tuple[SecurityAgentOutput, int, dict[str, int]]:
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
                format_untrusted_telemetry_block(agent_input.events),
            ]
        )

        async def _call() -> SecurityAgentOutput:
            return await self.llm_provider.generate_structured(
                system_prompt=SECURITY_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                response_schema=SecurityAgentOutput,
                temperature=0.1,
            )

        output, retry_count = await run_with_retries(
            _call,
            max_retries=max_retries,
            backoff_seconds=backoff_seconds,
            agent_name=self.agent_name,
        )
        return output, retry_count, extract_token_usage(self.llm_provider)
