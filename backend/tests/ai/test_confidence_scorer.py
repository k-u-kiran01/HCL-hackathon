from __future__ import annotations

from app.ai.scoring import HeuristicConfidenceScorer
from app.schemas.agent import RankedHypothesisItem


def test_exact_heuristic_confidence_formula_and_caps() -> None:
    hyp = RankedHypothesisItem(
        rank=1,
        title="DB Pool Exhaustion",
        description="Unclosed connections",
        supporting_evidence_ids=["e1", "e2", "e3", "e4"],
        contradicting_evidence_ids=[],
        affected_services=["checkout-service"],
        causal_chain=["deploy -> pool leak"],
        llm_raw_confidence=0.90,
    )
    supporting = [{"relevance_score": 0.90} for _ in range(4)]

    # 0.35*(4/4) + 0.25*0.90 + 0.20*(3/4) + 0.20*0.90 - 0.0 = 0.35 + 0.225 + 0.15 + 0.18 = 0.905
    score, basis = HeuristicConfidenceScorer.score(
        hypothesis=hyp,
        supporting_evidence=supporting,
        contradicting_evidence=[],
        agent_agreement_count=3,
        total_completed_agents=4,
    )
    assert score == 0.905
    assert basis == (
        "Heuristic score (uncalibrated): 35% evidence volume (4 verified), "
        "25% avg relevance (0.90), 20% cross-agent agreement (0.75), "
        "20% LLM prior (0.90), minus 0.00 contradiction penalty."
    )


def test_single_evidence_caps_at_055_and_bounds_enforced() -> None:
    single_score, _ = HeuristicConfidenceScorer.score(
        hypothesis={"llm_raw_confidence": 1.0},
        supporting_evidence=[{"relevance_score": 1.0}],
        contradicting_evidence=[],
        agent_agreement_count=4,
        total_completed_agents=4,
    )
    assert single_score <= 0.55

    # Max contradiction penalty capped at 0.40 and minimum confidence floor is 0.05
    floor_score, floor_basis = HeuristicConfidenceScorer.score(
        hypothesis={"llm_raw_confidence": 0.1},
        supporting_evidence=[],
        contradicting_evidence=[{"id": "c1"}, {"id": "c2"}, {"id": "c3"}, {"id": "c4"}],
        agent_agreement_count=0,
        total_completed_agents=4,
    )
    assert floor_score == 0.05
    assert "minus 0.40 contradiction penalty" in floor_basis
