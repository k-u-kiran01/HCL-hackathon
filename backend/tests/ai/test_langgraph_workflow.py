from __future__ import annotations

from uuid import uuid4

import pytest

from app.ai._compat import ServiceRegistry
from app.ai.llm.base import LLMTransientError
from app.ai.llm.mock_provider import MockLLMProvider
from app.ai.rag.retriever import KnowledgeRetriever
from app.ai.service import InvestigationService
from app.repositories.investigation_repo import InMemoryInvestigationStore
from app.schemas.agent import SecurityAgentOutput
from tests.ai.conftest import seed_scenario, seed_scn01_knowledge_article


@pytest.mark.asyncio
@pytest.mark.parametrize("scenario_id", ["SCN-01", "SCN-02", "SCN-03", "SCN-04"])
async def test_end_to_end_langgraph_workflow_for_all_core_scenarios(
    scenario_id: str,
    ephemeral_retriever: KnowledgeRetriever,
) -> None:
    store = InMemoryInvestigationStore()
    inc_id = seed_scenario(store, scenario_id)
    registry = ServiceRegistry()

    service = InvestigationService(
        llm_provider=MockLLMProvider(),
        retriever=ephemeral_retriever,
        sse_broker=registry.sse_broker,
        audit_logger=registry.audit_logger,
        backoff_seconds=(0.01, 0.01),
        sync_mode=True,
    )

    run = await service.start_investigation_run(
        db=store,
        incident_id=inc_id,
        trigger_reason="initial",
    )

    assert run.status == "completed"
    assert store.incidents[inc_id].status == "rca_ready"

    findings, _ = await service.repo.list_runs_by_incident(store, inc_id)
    assert len(findings) == 1
    agent_names = {af.agent_name for af in (findings[0].agent_findings or [])}
    assert agent_names == {
        "monitoring_agent",
        "log_analysis_agent",
        "security_agent",
        "knowledge_retrieval_agent",
        "root_cause_agent",
    }

    evidence_items, _ = await service.repo.list_evidence_by_incident(store, inc_id, run_id=run.id)
    assert len(evidence_items) >= 2
    # Zero fabricated evidence: every source_ref_id exists in correlated events or knowledge articles
    valid_ids = {str(eid) for eid in store.normalized_events} | {str(kid) for kid in store.knowledge_articles}
    assert all(ev.source_ref_id in valid_ids for ev in evidence_items)
    # Distractor in each scenario is flagged as contradictory
    assert any(ev.is_contradictory for ev in evidence_items)

    hyps, _ = await service.repo.list_hypotheses_by_incident(store, inc_id, run_id=run.id)
    assert len(hyps) >= 1
    assert hyps[0].rank == 1
    assert "Heuristic score (uncalibrated)" in hyps[0].confidence_basis
    expected_keywords = {
        "SCN-01": "pool",
        "SCN-02": "payment-gateway-proxy",
        "SCN-03": "memory leak",
        "SCN-04": "credential-stuffing",
    }
    assert expected_keywords[scenario_id] in hyps[0].title.lower()

    # Check SSE events emitted
    sse_types = [e["event_type"] for e in registry.sse_broker.published_events]
    assert "investigation.started" in sse_types
    assert "agent.started" in sse_types
    assert "agent.completed" in sse_types
    assert "evidence.discovered" in sse_types
    assert "rca.generated" in sse_types


@pytest.mark.asyncio
async def test_scn01_r_retrieves_scn01_knowledge_article(
    ephemeral_retriever: KnowledgeRetriever,
) -> None:
    store = InMemoryInvestigationStore()
    article_id = seed_scn01_knowledge_article(store, ephemeral_retriever)
    inc_id = seed_scenario(store, "SCN-01-R")
    registry = ServiceRegistry()

    service = InvestigationService(
        llm_provider=MockLLMProvider(),
        retriever=ephemeral_retriever,
        sse_broker=registry.sse_broker,
        audit_logger=registry.audit_logger,
        backoff_seconds=(0.01, 0.01),
        sync_mode=True,
    )
    run = await service.start_investigation_run(db=store, incident_id=inc_id, trigger_reason="initial")
    assert run.status == "completed"

    ev_items, _ = await service.repo.list_evidence_by_incident(
        store, inc_id, run_id=run.id, source_type="knowledge_article"
    )
    assert len(ev_items) == 1
    assert ev_items[0].source_ref_id == str(article_id)
    assert ev_items[0].discovered_by_agent == "knowledge_retrieval_agent"


@pytest.mark.asyncio
async def test_partial_specialist_failure_resilience_and_retry(
    ephemeral_retriever: KnowledgeRetriever,
) -> None:
    class _FlakySecurityMockProvider(MockLLMProvider):
        def __init__(self) -> None:
            super().__init__()
            self.sec_calls = 0

        async def generate_structured(self, system_prompt, user_prompt, response_schema, temperature=0.1):
            if response_schema is SecurityAgentOutput:
                self.sec_calls += 1
                raise LLMTransientError("Simulated upstream 503 for security_agent")
            return await super().generate_structured(system_prompt, user_prompt, response_schema, temperature)

    store = InMemoryInvestigationStore()
    inc_id = seed_scenario(store, "SCN-01")
    registry = ServiceRegistry()
    flaky_llm = _FlakySecurityMockProvider()

    service = InvestigationService(
        llm_provider=flaky_llm,
        retriever=ephemeral_retriever,
        sse_broker=registry.sse_broker,
        audit_logger=registry.audit_logger,
        max_retries=2,
        backoff_seconds=(0.005, 0.005),
        sync_mode=True,
    )
    run = await service.start_investigation_run(db=store, incident_id=inc_id, trigger_reason="initial")

    # 1 initial + 2 retries = 3 calls
    assert flaky_llm.sec_calls == 3
    assert run.status == "completed"
    full_run = await service.repo.get_run_with_findings(store, run.id)
    assert full_run is not None
    by_agent = {af.agent_name: af for af in full_run.agent_findings}
    assert by_agent["security_agent"].status == "failed"
    assert by_agent["monitoring_agent"].status == "completed"
    assert any("security_agent" in lim for lim in by_agent["root_cause_agent"].limitations_json)
    assert any(e["event_type"] == "agent.failed" for e in registry.sse_broker.published_events)


@pytest.mark.asyncio
async def test_targeted_reinvestigation_supersedes_prior_hypotheses(
    ephemeral_retriever: KnowledgeRetriever,
) -> None:
    store = InMemoryInvestigationStore()
    inc_id = seed_scenario(store, "SCN-01")
    registry = ServiceRegistry()

    service = InvestigationService(
        llm_provider=MockLLMProvider(),
        retriever=ephemeral_retriever,
        sse_broker=registry.sse_broker,
        audit_logger=registry.audit_logger,
        backoff_seconds=(0.005, 0.005),
        sync_mode=True,
    )

    run1 = await service.start_investigation_run(db=store, incident_id=inc_id, trigger_reason="initial")
    assert run1.run_number == 1

    # Simulate human rejection moving incident to pending_approval -> investigating via targeted reinvestigation
    store.incidents[inc_id].status = "pending_approval"
    run2 = await service.start_investigation_run(
        db=store,
        incident_id=inc_id,
        trigger_reason="rejection_feedback",
        feedback_text="Check db pool metrics and recent deployment on checkout-service again",
        target_agents=["monitoring_agent"],
    )
    assert run2.run_number == 2
    assert run2.status == "completed"

    all_hyps, _ = await service.repo.list_hypotheses_by_incident(store, inc_id)
    run1_hyps = [h for h in all_hyps if h.investigation_run_id == run1.id]
    run2_hyps = [h for h in all_hyps if h.investigation_run_id == run2.id]
    assert all(h.status == "superseded" for h in run1_hyps)
    assert all(h.status == "proposed" for h in run2_hyps)
    assert "rejection" in run2_hyps[0].description.lower() or "feedback" in run2_hyps[0].description.lower()


@pytest.mark.asyncio
async def test_all_specialists_fail_marks_run_failed(
    ephemeral_retriever: KnowledgeRetriever,
) -> None:
    class _AlwaysFailingLLM(MockLLMProvider):
        async def generate_structured(self, system_prompt, user_prompt, response_schema, temperature=0.1):
            raise LLMTransientError("Simulated total LLM outage")

    class _BrokenRetriever:
        async def search_knowledge_with_status(self, *, query, affected_services=None, top_k=4):
            raise RuntimeError("Hard RAG crash")

    store = InMemoryInvestigationStore()
    inc_id = seed_scenario(store, "SCN-01")
    registry = ServiceRegistry()

    service = InvestigationService(
        llm_provider=_AlwaysFailingLLM(),
        retriever=_BrokenRetriever(),  # type: ignore[arg-type]
        sse_broker=registry.sse_broker,
        audit_logger=registry.audit_logger,
        max_retries=1,
        backoff_seconds=(0.005, 0.005),
        sync_mode=True,
    )
    run = await service.start_investigation_run(db=store, incident_id=inc_id, trigger_reason="initial")
    assert run.status == "failed"
    assert store.incidents[inc_id].status == "investigating"
    hyps, _ = await service.repo.list_hypotheses_by_incident(store, inc_id, run_id=run.id)
    assert hyps == []


@pytest.mark.asyncio
async def test_async_background_execution_completes(
    ephemeral_retriever: KnowledgeRetriever,
) -> None:
    import asyncio

    store = InMemoryInvestigationStore()
    inc_id = seed_scenario(store, "SCN-02")
    registry = ServiceRegistry()

    service = InvestigationService(
        llm_provider=MockLLMProvider(),
        retriever=ephemeral_retriever,
        sse_broker=registry.sse_broker,
        audit_logger=registry.audit_logger,
        backoff_seconds=(0.005, 0.005),
        sync_mode=False,
    )
    run = await service.start_investigation_run(db=store, incident_id=inc_id, trigger_reason="initial")
    assert run.status == "queued"
    await asyncio.gather(*list(service._background_tasks))
    assert store.investigation_runs[run.id].status == "completed"
    assert store.incidents[inc_id].status == "rca_ready"
