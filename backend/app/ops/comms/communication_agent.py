from __future__ import annotations

import json
from typing import Any

from app.core.interfaces import LLMProviderProtocol
from app.schemas.ops import CommAudience, CommChannel, CommunicationAgentOutput


class CommunicationAgent:
    """Drafts audience-tailored stakeholder updates grounded in incident state."""

    def __init__(self, llm_provider: LLMProviderProtocol | None = None) -> None:
        self._llm = llm_provider

    def _deterministic_draft(
        self,
        *,
        incident: Any,
        primary_service_name: str,
        top_hypothesis: Any | None,
        latest_remediation: Any | None,
        latest_verification: Any | None,
        audience: CommAudience,
        channel: CommChannel,
    ) -> CommunicationAgentOutput:
        inc_key = getattr(incident, "incident_key", str(incident.id))
        severity = str(getattr(incident, "severity", "sev2")).upper()
        status = str(getattr(incident, "status", "investigating"))
        rca_text = (
            top_hypothesis.title if top_hypothesis else "Investigation in progress"
        )
        rem_text = (
            f"{latest_remediation.title} ({latest_remediation.status})"
            if latest_remediation
            else "No remediation proposed yet"
        )
        ver_text = (
            f"{latest_verification.status}: {latest_verification.summary}"
            if latest_verification
            else "Recovery verification pending"
        )

        if audience == "executive":
            title = f"[{severity}] {inc_key} Executive Brief — {incident.title}"
            body = (
                f"### Executive Summary\n"
                f"- **Incident:** {inc_key} ({severity}) affecting `{primary_service_name}`\n"
                f"- **Current Status:** `{status}`\n"
                f"- **Identified Root Cause:** {rca_text}\n"
                f"- **Mitigation Status:** {rem_text}\n"
                f"- **Verification:** {ver_text}\n"
            )
        elif audience == "customer_status":
            title = f"Service Notice ({inc_key}): {primary_service_name} Availability Update"
            impact_line = (
                "Service has been restored and recovery checks passed."
                if status in ("resolved", "closed")
                else f"Our engineering team is actively mitigating elevated errors affecting {primary_service_name}."
            )
            body = (
                f"### Status Update\n"
                f"{impact_line}\n\n"
                f"- **Current State:** {status.replace('_', ' ').title()}\n"
                f"- **Next Update:** In 15 minutes or upon status change.\n"
            )
        else:
            title = f"[{severity}] {inc_key} Engineering War Room Sync"
            body = (
                f"### Technical Incident Update\n"
                f"- **Primary Service:** `{primary_service_name}`\n"
                f"- **Lifecycle State:** `{status}`\n"
                f"- **Top RCA Hypothesis:** {rca_text}\n"
                f"- **Remediation Action:** {rem_text}\n"
                f"- **Recovery Verification:** {ver_text}\n"
            )

        return CommunicationAgentOutput(
            summary=f"Generated {audience} communication for {inc_key} ({status}).",
            confidence=0.9,
            relevant_services=[primary_service_name],
            title=title,
            body_markdown=body,
            channel=channel,
        )

    async def draft_update(
        self,
        *,
        incident: Any,
        primary_service_name: str,
        top_hypothesis: Any | None,
        latest_remediation: Any | None,
        latest_verification: Any | None,
        audience: CommAudience,
        channel: CommChannel,
    ) -> CommunicationAgentOutput:
        if self._llm is None:
            return self._deterministic_draft(
                incident=incident,
                primary_service_name=primary_service_name,
                top_hypothesis=top_hypothesis,
                latest_remediation=latest_remediation,
                latest_verification=latest_verification,
                audience=audience,
                channel=channel,
            )

        system_prompt = (
            "You are the Communication Agent for an Enterprise Incident War Room. "
            "Draft a concise, accurate Markdown update tailored to the requested audience. "
            "Do not fabricate metrics or claim recovery unless verification passed."
        )
        user_payload = {
            "incident_key": getattr(incident, "incident_key", str(incident.id)),
            "title": incident.title,
            "severity": str(incident.severity),
            "status": str(incident.status),
            "primary_service": primary_service_name,
            "audience": audience,
            "channel": channel,
            "top_hypothesis": top_hypothesis.title if top_hypothesis else None,
            "remediation_status": str(latest_remediation.status)
            if latest_remediation
            else None,
            "verification_status": str(latest_verification.status)
            if latest_verification
            else None,
        }
        try:
            output = await self._llm.generate_structured(
                system_prompt=system_prompt,
                user_prompt=json.dumps(user_payload),
                response_schema=CommunicationAgentOutput,
                temperature=0.2,
            )
            if isinstance(output, CommunicationAgentOutput):
                output.channel = channel
                return output
            if isinstance(output, dict) and output.get("body_markdown"):
                parsed = CommunicationAgentOutput.model_validate(output)
                parsed.channel = channel
                return parsed
        except Exception:
            pass

        return self._deterministic_draft(
            incident=incident,
            primary_service_name=primary_service_name,
            top_hypothesis=top_hypothesis,
            latest_remediation=latest_remediation,
            latest_verification=latest_verification,
            audience=audience,
            channel=channel,
        )
