from __future__ import annotations

from uuid import UUID

import pytest
from app.db.models import AuditLog
from app.ops.audit.audit_service import GENESIS_PREV_HASH, AuditService


@pytest.mark.asyncio
async def test_audit_hash_chain_and_tamper_detection(ops_env):
    client = ops_env["client"]
    approver_headers = {"Authorization": f"Bearer {ops_env['tokens']['approver']}"}

    # Login creates first audit entry
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "approver@warroom.local", "password": "warroom123"},
    )
    assert login_resp.status_code == 200

    # Append additional audit entries directly via AuditService
    audit_svc = AuditService()
    async with ops_env["session_factory"]() as db:
        await audit_svc.log(
            db,
            actor_type="agent",
            actor_id="remediation_agent",
            action="remediation.proposed",
            resource_type="remediation_action",
            resource_id="act-1",
            details={"step": 1},
        )
        await audit_svc.log(
            db,
            actor_type="user",
            actor_id="approver@warroom.local",
            action="remediation.approved",
            resource_type="remediation_action",
            resource_id="act-1",
            details={"step": 2},
        )
        await db.commit()

    audit_resp = await client.get("/api/v1/audit", headers=approver_headers)
    assert audit_resp.status_code == 200
    payload = audit_resp.json()
    assert payload["chain_valid"] is True
    assert payload["total"] >= 3
    # Oldest entry starts at genesis prev_hash
    oldest = payload["items"][-1]
    assert oldest["prev_hash"] == GENESIS_PREV_HASH

    # Tamper with a row's details_json in DB -> verify chain_valid becomes False
    tamper_id = UUID(payload["items"][0]["id"])
    async with ops_env["session_factory"]() as db:
        row = await db.get(AuditLog, tamper_id)
        row.details_json = {"tampered": True}
        await db.commit()

    tampered_resp = await client.get("/api/v1/audit", headers=approver_headers)
    assert tampered_resp.status_code == 200
    assert tampered_resp.json()["chain_valid"] is False
