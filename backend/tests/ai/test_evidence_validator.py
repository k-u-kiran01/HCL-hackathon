from __future__ import annotations

from uuid import uuid4

import pytest

from app.ai.agents.root_cause_agent import RootCauseAgent
from app.ai.llm.mock_provider import MockLLMProvider
from app.ai.scoring import EvidenceValidator, HeuristicConfidenceScorer
from app.schemas.agent import EvidenceReference


def test_fabricated_source_ref_ids_are_stripped() -> None:
    real_id = str(uuid4())
    fake_id = str(uuid4())
    raw_art_id = uuid4()

    refs = [
        EvidenceReference(
            source_type="log",
            source_ref_id=real_id,
            title="Real error event",
            excerpt="SQLAlchemyTimeoutError",
            relevance_score=0.92,
        ),
        EvidenceReference(
            source_type="metric",
            source_ref_id=fake_id,
            title="Hallucinated metric",
            excerpt="Fabricated spike",
            relevance_score=0.99,
        ),
    ]

    validated, rejected_count, warnings = EvidenceValidator.validate_with_warnings(
        raw_refs=refs,
        valid_source_ref_ids={real_id},
        event_artifact_map={real_id: raw_art_id},
    )

    assert rejected_count == 1
    assert len(validated) == 1
    assert validated[0].source_ref_id == real_id
    assert validated[0].raw_artifact_id == raw_art_id
    assert len(warnings) == 1
    assert fake_id in warnings[0]


def test_validate_signature_returns_tuple() -> None:
    real_id = str(uuid4())
    refs = [
        {"source_type": "alert", "source_ref_id": real_id, "title": "Alert", "excerpt": "504", "relevance_score": 0.8},
        {"source_type": "alert", "source_ref_id": "nonexistent-id", "title": "Fake", "excerpt": "x", "relevance_score": 0.9},
    ]
    validated, rejected = EvidenceValidator.validate(refs, {real_id})
    assert len(validated) == 1
    assert rejected == 1


@pytest.mark.asyncio
async def test_insufficient_evidence_caps_confidence_and_avoids_hallucination() -> None:
    rca_agent = RootCauseAgent(MockLLMProvider())
    output, retry_count, _ = await rca_agent.run(
        incident_context={"id": str(uuid4()), "title": "Unknown Outage", "severity": "sev2", "primary_service": "checkout-service"},
        investigation_run_id=str(uuid4()),
        service_topology={},
        agent_outputs=[],
        validated_evidence=[],
        contradictions=[],
    )

    assert retry_count == 0
    assert output.insufficient_evidence is True
    assert len(output.hypotheses) == 1
    assert output.hypotheses[0].title == "Insufficient Evidence — Manual Triage Required"
    assert output.hypotheses[0].supporting_evidence_ids == []

    score, basis = HeuristicConfidenceScorer.score(
        hypothesis=output.hypotheses[0],
        supporting_evidence=[],
        contradicting_evidence=[],
        agent_agreement_count=0,
        total_completed_agents=4,
    )
    assert score <= 0.20
    assert "Heuristic score (uncalibrated)" in basis
