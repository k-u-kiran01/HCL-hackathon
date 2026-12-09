from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from app.db.models import HumanApproval, RemediationAction
from tests.ops.conftest import seed_rca_ready_incident


@pytest.mark.asyncio
async def test_direct_execute_without_approval_and_hash_mismatches_blocked(ops_env):
    client = ops_env["client"]
    tokens = ops_env["tokens"]
    approver_headers = {"Authorization": f"Bearer {tokens['approver']}"}

    inc, _, _ = await seed_rca_ready_incident(
        ops_env["session_factory"], ops_env["services"]["checkout-service"]
    )
    propose_resp = await client.post(
        f"/api/v1/incidents/{inc.id}/remediations/propose",
        headers={"Authorization": f"Bearer {tokens['responder']}"},
    )
    assert propose_resp.status_code == 201
    action = propose_resp.json()[0]

    # Direct execution without approval -> 409 APPROVAL_REQUIRED
    exec_no_app = await client.post(
        f"/api/v1/remediations/{action['id']}/execute",
        headers={**approver_headers, "Idempotency-Key": "no-approval-1"},
    )
    assert exec_no_app.status_code == 409
    assert exec_no_app.json()["error"]["code"] == "APPROVAL_REQUIRED"

    # Stale version -> 409 STALE_APPROVAL_MISMATCH
    stale_ver = await client.post(
        f"/api/v1/remediations/{action['id']}/approve",
        headers=approver_headers,
        json={
            "action_version": action["version"] + 1,
            "action_parameters_sha256": action["parameters_sha256"],
            "rationale": "Wrong version",
        },
    )
    assert stale_ver.status_code == 409
    assert stale_ver.json()["error"]["code"] == "STALE_APPROVAL_MISMATCH"

    # Tampered SHA-256 -> 409 STALE_APPROVAL_MISMATCH
    bad_hash = await client.post(
        f"/api/v1/remediations/{action['id']}/approve",
        headers=approver_headers,
        json={
            "action_version": action["version"],
            "action_parameters_sha256": "a" * 64,
            "rationale": "Tampered hash",
        },
    )
    assert bad_hash.status_code == 409
    assert bad_hash.json()["error"]["code"] == "STALE_APPROVAL_MISMATCH"


@pytest.mark.asyncio
async def test_expired_approval_and_idempotency_guarantees(ops_env):
    client = ops_env["client"]
    tokens = ops_env["tokens"]
    approver_headers = {"Authorization": f"Bearer {tokens['approver']}"}

    # Case 1: Expired approval blocks execution and marks action expired
    inc1, _, _ = await seed_rca_ready_incident(
        ops_env["session_factory"],
        ops_env["services"]["checkout-service"],
        incident_key="INC-2026-EXP1",
    )
    p1 = (
        await client.post(
            f"/api/v1/incidents/{inc1.id}/remediations/propose",
            headers=approver_headers,
        )
    ).json()[0]

    app1 = await client.post(
        f"/api/v1/remediations/{p1['id']}/approve",
        headers=approver_headers,
        json={
            "action_version": p1["version"],
            "action_parameters_sha256": p1["parameters_sha256"],
            "rationale": "Approved before expiry",
        },
    )
    assert app1.status_code == 200
    approval_id = UUID(app1.json()["id"])

    async with ops_env["session_factory"]() as db:
        row = await db.get(HumanApproval, approval_id)
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        await db.commit()

    exec_expired = await client.post(
        f"/api/v1/remediations/{p1['id']}/execute",
        headers={**approver_headers, "Idempotency-Key": "expired-key-1"},
    )
    assert exec_expired.status_code == 409
    assert exec_expired.json()["error"]["code"] == "APPROVAL_EXPIRED"

    async with ops_env["session_factory"]() as db:
        act_row = await db.get(RemediationAction, UUID(p1["id"]))
        assert act_row.status == "expired"

    # Case 2: Duplicate idempotency_key returns existing ExecutionRun without re-executing
    inc2, _, _ = await seed_rca_ready_incident(
        ops_env["session_factory"],
        ops_env["services"]["checkout-service"],
        incident_key="INC-2026-IDEM2",
    )
    p2 = (
        await client.post(
            f"/api/v1/incidents/{inc2.id}/remediations/propose",
            headers=approver_headers,
        )
    ).json()[0]
    await client.post(
        f"/api/v1/remediations/{p2['id']}/approve",
        headers=approver_headers,
        json={
            "action_version": p2["version"],
            "action_parameters_sha256": p2["parameters_sha256"],
            "rationale": "Approved for idempotency check",
        },
    )

    first_exec = await client.post(
        f"/api/v1/remediations/{p2['id']}/execute",
        headers={**approver_headers, "Idempotency-Key": "idem-same-key-99"},
    )
    assert first_exec.status_code == 200
    second_exec = await client.post(
        f"/api/v1/remediations/{p2['id']}/execute",
        headers={**approver_headers, "Idempotency-Key": "idem-same-key-99"},
    )
    assert second_exec.status_code == 200
    assert first_exec.json()["execution"]["id"] == second_exec.json()["execution"]["id"]

    exec_list = await client.get(
        f"/api/v1/incidents/{inc2.id}/executions",
        headers=approver_headers,
    )
    assert exec_list.json()["total"] == 1
