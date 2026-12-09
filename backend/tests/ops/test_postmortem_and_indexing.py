from __future__ import annotations

from uuid import UUID

import pytest
from app.ops.knowledge.chunker import chunk_markdown, format_chunk_id
from app.ops.knowledge.indexer import KnowledgeIndexer
from tests.ops.conftest import FakeChromaCollection, seed_rca_ready_incident


@pytest.mark.asyncio
async def test_postmortem_creates_artifact_knowledge_and_indexes_chroma(
    ops_env, monkeypatch
):
    client = ops_env["client"]
    tokens = ops_env["tokens"]
    approver_headers = {"Authorization": f"Bearer {tokens['approver']}"}
    responder_headers = {"Authorization": f"Bearer {tokens['responder']}"}

    fake_collection = FakeChromaCollection()

    # Patch KnowledgeIndexer._get_collection to use FakeChromaCollection
    monkeypatch.setattr(
        KnowledgeIndexer,
        "_get_collection",
        lambda self: fake_collection,
    )

    inc, _, _ = await seed_rca_ready_incident(
        ops_env["session_factory"],
        ops_env["services"]["checkout-service"],
        scenario_id="SCN-01",
        incident_key="INC-PM-01",
    )

    # Execute full remediation to reach 'resolved'
    action = (
        await client.post(
            f"/api/v1/incidents/{inc.id}/remediations/propose",
            headers=responder_headers,
        )
    ).json()[0]
    await client.post(
        f"/api/v1/remediations/{action['id']}/approve",
        headers=approver_headers,
        json={
            "action_version": action["version"],
            "action_parameters_sha256": action["parameters_sha256"],
            "rationale": "Approve rollback",
        },
    )
    exec_resp = await client.post(
        f"/api/v1/remediations/{action['id']}/execute",
        headers={**approver_headers, "Idempotency-Key": "pm-exec-1"},
    )
    assert exec_resp.json()["incident_status"] == "resolved"

    # Generate communication update as well
    comm_resp = await client.post(
        f"/api/v1/incidents/{inc.id}/communications/generate",
        headers=responder_headers,
        json={"audience": "executive", "channel": "war_room"},
    )
    assert comm_resp.status_code == 201
    assert comm_resp.json()["audience"] == "executive"

    # Generate postmortem
    pm_resp = await client.post(
        f"/api/v1/incidents/{inc.id}/postmortem",
        headers=responder_headers,
    )
    assert pm_resp.status_code == 201
    pm_data = pm_resp.json()
    assert pm_data["incident_status"] == "closed"
    assert pm_data["warning"] is None
    article = pm_data["article"]
    assert article["is_indexed"] is True
    assert article["raw_artifact_id"] == pm_data["artifact_id"]

    # Verify deterministic ka:{article_id}:chunk:{idx} IDs and metadata in ChromaDB
    expected_prefix = f"ka:{article['id']}:chunk:"
    indexed_ids = [
        cid for cid in fake_collection.records if cid.startswith(expected_prefix)
    ]
    assert len(indexed_ids) >= 1
    first_meta = fake_collection.records[format_chunk_id(UUID(article["id"]), 0)][
        "metadata"
    ]
    assert first_meta["article_id"] == article["id"]
    assert first_meta["primary_service"] == "checkout-service"
    assert first_meta["severity"] == "sev1"

    # Search knowledge endpoint works (fallback keyword search when vector_search not registered)
    search_resp = await client.get(
        "/api/v1/knowledge/search?q=checkout+orders-db&service=checkout-service",
        headers=responder_headers,
    )
    assert search_resp.status_code == 200
    assert search_resp.json()["total"] >= 1


@pytest.mark.asyncio
async def test_postmortem_resilient_when_chroma_unavailable(ops_env, monkeypatch):
    client = ops_env["client"]
    approver_headers = {"Authorization": f"Bearer {ops_env['tokens']['approver']}"}

    def _broken_collection(self):
        raise ConnectionError("ChromaDB unreachable")

    monkeypatch.setattr(KnowledgeIndexer, "_get_collection", _broken_collection)

    inc, _, _ = await seed_rca_ready_incident(
        ops_env["session_factory"],
        ops_env["services"]["checkout-service"],
        scenario_id="SCN-01",
        incident_key="INC-PM-OFFLINE",
    )
    action = (
        await client.post(
            f"/api/v1/incidents/{inc.id}/remediations/propose",
            headers=approver_headers,
        )
    ).json()[0]
    await client.post(
        f"/api/v1/remediations/{action['id']}/approve",
        headers=approver_headers,
        json={
            "action_version": action["version"],
            "action_parameters_sha256": action["parameters_sha256"],
            "rationale": "Approve rollback",
        },
    )
    await client.post(
        f"/api/v1/remediations/{action['id']}/execute",
        headers={**approver_headers, "Idempotency-Key": "pm-offline-1"},
    )

    pm_resp = await client.post(
        f"/api/v1/incidents/{inc.id}/postmortem",
        headers=approver_headers,
    )
    assert pm_resp.status_code == 201
    pm_data = pm_resp.json()
    assert pm_data["article"]["is_indexed"] is False
    assert pm_data["warning"] is not None
    assert "ChromaDB" in pm_data["warning"]


def test_chunker_sliding_window_overlap():
    long_body = " ".join(f"tok{i}" for i in range(600))
    md = f"## Root Cause\n{long_body}\n\n## Prevention\nShort prevention text."
    chunks = chunk_markdown(md, max_tokens=512, overlap_tokens=64)
    assert len(chunks) == 3
    assert chunks[0].section == "root_cause"
    assert chunks[1].section == "root_cause"
    assert chunks[2].section == "prevention"
