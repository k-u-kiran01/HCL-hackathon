from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.ai import register
from app.ai._compat import ServiceRegistry
from app.ai.llm.anthropic_provider import AnthropicLLMProvider
from app.ai.llm.factory import get_llm_provider
from app.ai.llm.gemini_provider import GeminiLLMProvider
from app.ai.llm.mock_provider import MockLLMProvider
from app.ai.llm.openai_provider import OpenAILLMProvider
from app.ai.rag.retriever import KnowledgeRetriever
from app.repositories.investigation_repo import InMemoryInvestigationStore
from tests.ai.conftest import seed_scenario


def _build_test_app(
    store: InMemoryInvestigationStore,
    retriever: KnowledgeRetriever,
    *,
    role: str = "responder",
) -> FastAPI:
    app = FastAPI()
    app.state.in_memory_db = store

    @app.middleware("http")
    async def inject_test_user(request, call_next):
        request.state.user = SimpleNamespace(
            id=uuid4(),
            email=f"{role}@warroom.local",
            full_name=f"Test {role}",
            role=role,
        )
        return await call_next(request)

    registry = ServiceRegistry()
    register(
        app,
        registry,
        llm_provider=MockLLMProvider(),
        retriever=retriever,
        sync_mode=True,
        backoff_seconds=(0.005, 0.005),
    )
    return app


@pytest.mark.asyncio
async def test_investigations_api_endpoints_and_rbac(ephemeral_retriever: KnowledgeRetriever) -> None:
    store = InMemoryInvestigationStore()
    inc_id = seed_scenario(store, "SCN-01")

    # Viewer cannot trigger investigation (403)
    viewer_app = _build_test_app(store, ephemeral_retriever, role="viewer")
    async with AsyncClient(transport=ASGITransport(app=viewer_app), base_url="http://test") as client:
        resp_forbidden = await client.post(
            f"/api/v1/incidents/{inc_id}/investigations",
            json={"trigger_reason": "manual"},
        )
        assert resp_forbidden.status_code == 403

    # Responder can trigger investigation (202 Accepted)
    responder_app = _build_test_app(store, ephemeral_retriever, role="responder")
    async with AsyncClient(transport=ASGITransport(app=responder_app), base_url="http://test") as client:
        post_resp = await client.post(
            f"/api/v1/incidents/{inc_id}/investigations",
            json={
                "trigger_reason": "manual",
                "feedback_text": None,
                "target_agents": None,
            },
        )
        assert post_resp.status_code == 202
        trig_data = post_resp.json()
        run_id = trig_data["investigation_run_id"]
        assert trig_data["incident_id"] == str(inc_id)
        assert trig_data["run_number"] == 1
        assert trig_data["langgraph_thread_id"] == f"inc-{inc_id}-run-1"

        # 2. List investigations for incident
        list_resp = await client.get(f"/api/v1/incidents/{inc_id}/investigations")
        assert list_resp.status_code == 200
        list_data = list_resp.json()
        assert list_data["total"] == 1
        assert list_data["items"][0]["id"] == run_id
        assert list_data["items"][0]["status"] == "completed"

        # 3. Get run detail with agent findings
        run_resp = await client.get(f"/api/v1/investigations/{run_id}")
        assert run_resp.status_code == 200
        run_data = run_resp.json()
        assert len(run_data["agent_findings"]) == 5

        # 4. List evidence (all + filtered by is_contradictory=true)
        ev_resp = await client.get(f"/api/v1/incidents/{inc_id}/evidence?run_id={run_id}")
        assert ev_resp.status_code == 200
        ev_data = ev_resp.json()
        assert ev_data["total"] >= 2

        contra_resp = await client.get(
            f"/api/v1/incidents/{inc_id}/evidence?run_id={run_id}&is_contradictory=true"
        )
        assert contra_resp.status_code == 200
        assert contra_resp.json()["total"] >= 1
        assert all(item["is_contradictory"] is True for item in contra_resp.json()["items"])

        # 5. List hypotheses ordered by rank ASC
        hyp_resp = await client.get(f"/api/v1/incidents/{inc_id}/hypotheses?run_id={run_id}")
        assert hyp_resp.status_code == 200
        hyp_data = hyp_resp.json()
        assert hyp_data["total"] >= 1
        ranks = [h["rank"] for h in hyp_data["items"]]
        assert ranks == sorted(ranks)

        # 404 checks
        missing_id = uuid4()
        assert (await client.get(f"/api/v1/investigations/{missing_id}")).status_code == 404
        assert (await client.get(f"/api/v1/incidents/{missing_id}/hypotheses")).status_code == 404


def test_llm_provider_factory_selection() -> None:
    assert isinstance(get_llm_provider(SimpleNamespace(LLM_PROVIDER="mock", LLM_MODEL="m")), MockLLMProvider)
    assert isinstance(
        get_llm_provider(SimpleNamespace(LLM_PROVIDER="gemini", LLM_MODEL="gemini-2.5-flash", LLM_API_KEY="k")),
        GeminiLLMProvider,
    )
    assert isinstance(
        get_llm_provider(SimpleNamespace(LLM_PROVIDER="openai", LLM_MODEL="gpt-4o-mini", LLM_API_KEY="k")),
        OpenAILLMProvider,
    )
    assert isinstance(
        get_llm_provider(SimpleNamespace(LLM_PROVIDER="anthropic", LLM_MODEL="claude-3-5-sonnet-latest", LLM_API_KEY="k")),
        AnthropicLLMProvider,
    )
