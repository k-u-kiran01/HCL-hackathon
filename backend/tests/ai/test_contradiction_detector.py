from __future__ import annotations

from uuid import uuid4

from app.ai.scoring import ContradictionDetector, HeuristicConfidenceScorer


def test_contradiction_detector_flags_security_and_distractor_signals() -> None:
    ev_attack_id = str(uuid4())
    ev_cdn_id = str(uuid4())
    ev_real_id = str(uuid4())

    evidence_list = [
        {
            "id": ev_real_id,
            "discovered_by_agent": "monitoring_agent",
            "source_type": "metric",
            "source_ref_id": str(uuid4()),
            "title": "orders-db pool 50/50",
            "excerpt": "active connections 50/50",
            "relevance_score": 0.92,
            "is_contradictory": False,
            "metadata_json": {"service_name": "orders-db"},
        },
        {
            "id": ev_attack_id,
            "discovered_by_agent": "log_analysis_agent",
            "source_type": "security",
            "source_ref_id": str(uuid4()),
            "title": "Low score suspicious brute notice",
            "excerpt": "possible attack probe",
            "relevance_score": 0.35,
            "is_contradictory": False,
            "metadata_json": {"service_name": "checkout-service"},
        },
        {
            "id": ev_cdn_id,
            "discovered_by_agent": "monitoring_agent",
            "source_type": "alert",
            "source_ref_id": "cdn-event-1",
            "title": "CDN 404 spike on catalog-service",
            "excerpt": "minor 404 spike",
            "relevance_score": 0.25,
            "is_contradictory": False,
            "metadata_json": {"service_name": "catalog-service"},
        },
    ]

    agent_outputs = [
        {
            "agent_name": "security_agent",
            "status": "completed",
            "structured_details": {"threat_detected": False},
        },
        {
            "agent_name": "log_analysis_agent",
            "status": "completed",
            "structured_details": {
                "red_herrings_dismissed": [{"event_id": "cdn-event-1", "reason": "unrelated CDN static asset 404"}]
            },
        },
    ]

    contradictions = ContradictionDetector.detect(
        evidence_list=evidence_list,
        agent_outputs=agent_outputs,
        service_topology={"neighbors": ["checkout-service", "orders-db", "api-gateway"]},
        primary_service="checkout-service",
    )

    assert len(contradictions) == 2
    by_id = {e["id"]: e for e in evidence_list}
    assert by_id[ev_real_id]["is_contradictory"] is False
    assert by_id[ev_attack_id]["is_contradictory"] is True
    assert by_id[ev_cdn_id]["is_contradictory"] is True

    # Contradicting evidence reduces heuristic confidence
    score_no_contra, _ = HeuristicConfidenceScorer.score(
        {"llm_raw_confidence": 0.85},
        supporting_evidence=[by_id[ev_real_id], by_id[ev_real_id]],
        contradicting_evidence=[],
        agent_agreement_count=2,
        total_completed_agents=4,
    )
    score_with_contra, basis = HeuristicConfidenceScorer.score(
        {"llm_raw_confidence": 0.85},
        supporting_evidence=[by_id[ev_real_id], by_id[ev_real_id]],
        contradicting_evidence=[by_id[ev_attack_id], by_id[ev_cdn_id]],
        agent_agreement_count=2,
        total_completed_agents=4,
    )
    assert score_with_contra < score_no_contra
    assert "minus 0.30 contradiction penalty" in basis
