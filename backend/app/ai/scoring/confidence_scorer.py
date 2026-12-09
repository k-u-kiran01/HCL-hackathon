from __future__ import annotations

from typing import Any


class HeuristicConfidenceScorer:
    """Deterministic, explicitly non-calibrated heuristic confidence scorer (Section 11.A)."""

    @staticmethod
    def score(
        hypothesis: Any,
        supporting_evidence: list[dict[str, Any]],
        contradicting_evidence: list[dict[str, Any]],
        agent_agreement_count: int,
        total_completed_agents: int = 4,
    ) -> tuple[float, str]:
        """Compute heuristic confidence score and transparent confidence_basis string."""
        n_sup = len(supporting_evidence)
        support_factor = min(1.0, n_sup / 4.0)

        if supporting_evidence:
            avg_rel = sum(float(e.get("relevance_score", 0.5)) for e in supporting_evidence) / n_sup
        else:
            avg_rel = 0.0

        denom = max(1, total_completed_agents)
        a_agree = max(0.0, min(1.0, agent_agreement_count / denom))

        if isinstance(hypothesis, dict):
            l_raw = float(hypothesis.get("llm_raw_confidence", 0.5))
        else:
            l_raw = float(getattr(hypothesis, "llm_raw_confidence", 0.5))
        l_raw = max(0.0, min(1.0, l_raw))

        c_pen = min(0.40, 0.15 * len(contradicting_evidence))

        heuristic_score = (
            0.35 * support_factor
            + 0.25 * avg_rel
            + 0.20 * a_agree
            + 0.20 * l_raw
            - c_pen
        )

        # Hard cap when evidence is insufficient
        if n_sup == 0:
            heuristic_score = min(heuristic_score, 0.20)
        elif n_sup == 1:
            heuristic_score = min(heuristic_score, 0.55)

        final_confidence = round(max(0.05, min(0.95, heuristic_score)), 3)

        confidence_basis = (
            f"Heuristic score (uncalibrated): 35% evidence volume ({n_sup} verified), "
            f"25% avg relevance ({avg_rel:.2f}), 20% cross-agent agreement ({a_agree:.2f}), "
            f"20% LLM prior ({l_raw:.2f}), minus {c_pen:.2f} contradiction penalty."
        )
        return final_confidence, confidence_basis
