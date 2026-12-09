from __future__ import annotations

from typing import Any


class ContradictionDetector:
    """Deterministic detector for conflicting cross-agent evidence and unrelated distractors."""

    @staticmethod
    def detect(
        evidence_list: list[dict[str, Any]],
        agent_outputs: list[dict[str, Any]],
        *,
        service_topology: dict[str, Any] | None = None,
        primary_service: str | None = None,
    ) -> list[dict[str, Any]]:
        """Inspect validated evidence and agent findings, flagging conflicts in-place."""
        contradictions: list[dict[str, Any]] = []
        seen_evidence_ids: set[str] = set()

        outputs_by_agent: dict[str, dict[str, Any]] = {
            str(out.get("agent_name", "")): out for out in agent_outputs if out.get("status") == "completed"
        }

        # Collect known topology neighbor names
        connected_services: set[str] = set()
        if primary_service:
            connected_services.add(primary_service.lower())
        topo = service_topology or {}
        for key in ("upstream", "downstream", "neighbors", "nodes", "services"):
            items = topo.get(key) or []
            for item in items:
                if isinstance(item, str):
                    connected_services.add(item.lower())
                elif isinstance(item, dict) and item.get("name"):
                    connected_services.add(str(item["name"]).lower())

        # Collect red herrings explicitly dismissed by LogAnalysisAgent
        dismissed_event_ids: set[str] = set()
        log_out = outputs_by_agent.get("log_analysis_agent", {})
        log_details = log_out.get("structured_details") or {}
        for rh in log_details.get("red_herrings_dismissed") or []:
            if isinstance(rh, dict) and rh.get("event_id"):
                dismissed_event_ids.add(str(rh["event_id"]))

        # Security agent stance
        sec_out = outputs_by_agent.get("security_agent", {})
        sec_details = sec_out.get("structured_details") or {}
        security_threat_detected = bool(sec_details.get("threat_detected", False))

        # Monitoring agent anomalous services
        mon_out = outputs_by_agent.get("monitoring_agent", {})
        mon_details = mon_out.get("structured_details") or {}
        mon_anomalous_services = {
            str(m.get("service", "")).lower()
            for m in (mon_details.get("anomalous_metrics") or [])
            if isinstance(m, dict) and m.get("service")
        }
        mon_services_checked = {
            str(s).lower() for s in (mon_out.get("relevant_services") or []) if s
        }

        def _record(ev: dict[str, Any], reason: str, conflict_type: str) -> None:
            ev["is_contradictory"] = True
            ev_id = str(ev.get("id") or ev.get("source_ref_id") or "")
            if ev_id in seen_evidence_ids:
                return
            seen_evidence_ids.add(ev_id)
            contradictions.append(
                {
                    "evidence_id": ev_id,
                    "source_ref_id": str(ev.get("source_ref_id", "")),
                    "conflict_type": conflict_type,
                    "description": reason,
                }
            )

        for ev in evidence_list:
            meta = ev.get("metadata_json") or ev.get("metadata") or {}
            ev_svc = str(meta.get("service_name") or "").lower()
            src_ref = str(ev.get("source_ref_id") or "")
            src_type = str(ev.get("source_type") or "")
            rel = float(ev.get("relevance_score", 0.5))
            text_blob = f"{ev.get('title', '')} {ev.get('excerpt', '')}".lower()

            # 1. Preserve agent-flagged contradictions
            if ev.get("is_contradictory"):
                _record(
                    ev,
                    f"Signal flagged as contradictory/distractor: {ev.get('title', src_ref)}",
                    "agent_flagged_contradiction",
                )
                continue

            # 2. Dismissed red herring from LogAnalysisAgent
            if src_ref in dismissed_event_ids or meta.get("distractor_candidate"):
                _record(
                    ev,
                    f"Red herring / distractor signal dismissed on '{ev_svc or 'unrelated service'}': {ev.get('title', '')}",
                    "red_herring_distractor",
                )
                continue

            # 3. Security Agent says threat_detected=False while low-score security/alert claims attack
            if (
                "security_agent" in outputs_by_agent
                and not security_threat_detected
                and (src_type == "security" or any(tok in text_blob for tok in ("attack", "intrusion", "exploit", "brute")))
                and rel < 0.70
            ):
                _record(
                    ev,
                    "Security Agent reported threat_detected=False, contradicting low-confidence attack/security alert.",
                    "security_non_threat_conflict",
                )
                continue

            # 4. Unrelated service distractor (outside connected topology & low relevance)
            if (
                connected_services
                and ev_svc
                and ev_svc not in connected_services
                and rel < 0.50
            ):
                _record(
                    ev,
                    f"Service '{ev_svc}' is disconnected from primary topology ({primary_service}) with low relevance ({rel:.2f}).",
                    "unrelated_topology_distractor",
                )
                continue

            # 5. Log Analysis blames a service where Monitoring explicitly checked & saw zero metric anomalies
            if (
                ev.get("discovered_by_agent") == "log_analysis_agent"
                and "monitoring_agent" in outputs_by_agent
                and ev_svc
                and ev_svc in mon_services_checked
                and mon_anomalous_services
                and ev_svc not in mon_anomalous_services
                and rel < 0.55
            ):
                _record(
                    ev,
                    f"Monitoring Agent observed healthy metrics on '{ev_svc}', conflicting with low-relevance log signal.",
                    "metric_vs_log_conflict",
                )

        return contradictions
