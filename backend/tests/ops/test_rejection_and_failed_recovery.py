from __future__ import annotations

from uuid import uuid4

import pytest
from app.db.models import Incident, RemediationAction
from app.ops.remediation.catalog import compute_parameters_sha256
from tests.ops.conftest import seed_rca_ready_incident


@pytest.mark.asyncio
async def test_rejection_triggers_targeted_reinvestigation(ops_env):
    client = ops_env["client"]
    tokens = ops_env["tokens"]
    approver_headers = {"Authorization": f"Bearer {tokens['approver']}"}

    inc, _, _ = await seed_rca_ready_incident(
        ops_env["session_factory"], ops_env["services"]["checkout-service"]
    )
    action = (
        await client.post(
            f"/api/v1/incidents/{inc.id}/remediations/propose",
            headers={"Authorization": f"Bearer {tokens['responder']}"},
        )
    ).json()[0]

    rej = await client.post(
        f"/api/v1/remediations/{action['id']}/reject",
        headers=approver_headers,
        json={
            "rationale": "Check auth logs and security events before rolling back.",
            "target_agents": ["security_agent", "log_analysis_agent"],
        },
    )
    assert rej.status_code == 200
    body = rej.json()
    assert body["action_status"] == "rejected"

    calls = ops_env["spy_trigger"].calls
    assert len(calls) == 1
    assert calls[0].incident_id == inc.id
    assert calls[0].trigger_reason == "rejection_feedback"
    assert "security" in (calls[0].feedback_text or "").lower()
    assert calls[0].target_agents == ["security_agent", "log_analysis_agent"]

    async with ops_env["session_factory"]() as db:
        refreshed = await db.get(Incident, inc.id)
        assert refreshed.status == "investigating"


@pytest.mark.asyncio
async def test_successful_execution_and_recovery_across_scenarios(ops_env):
    client = ops_env["client"]
    approver_headers = {"Authorization": f"Bearer {ops_env['tokens']['approver']}"}

    scenarios = [
        ("SCN-01", "checkout-service", "INC-SCN-01"),
        ("SCN-02", "payment-gateway-proxy", "INC-SCN-02"),
        ("SCN-03", "inventory-service", "INC-SCN-03"),
        ("SCN-04", "auth-service", "INC-SCN-04"),
    ]
    for sid, svc_name, inc_key in scenarios:
        inc, _, _ = await seed_rca_ready_incident(
            ops_env["session_factory"],
            ops_env["services"][svc_name],
            scenario_id=sid,
            incident_key=inc_key,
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
                "rationale": f"Verified fix for {sid}",
            },
        )
        exec_resp = await client.post(
            f"/api/v1/remediations/{action['id']}/execute",
            headers={**approver_headers, "Idempotency-Key": f"exec-{sid}"},
        )
        assert exec_resp.status_code == 200
        data = exec_resp.json()
        assert data["execution"]["status"] == "succeeded"
        assert data["execution"]["stdout_artifact_id"] is not None
        assert data["verification"]["status"] == "passed"
        assert data["incident_status"] == "resolved"


@pytest.mark.asyncio
async def test_ineffective_remediation_fails_recovery_and_loops_back_without_bypass(
    ops_env,
):
    client = ops_env["client"]
    approver_headers = {"Authorization": f"Bearer {ops_env['tokens']['approver']}"}
    checkout_svc = ops_env["services"]["checkout-service"]

    inc, run, hyp = await seed_rca_ready_incident(
        ops_env["session_factory"],
        checkout_svc,
        scenario_id="SCN-01",
        incident_key="INC-FAIL-REC-1",
    )

    # Seed an ineffective action (flush_cache does NOT fix SCN-01 DB pool leak)
    params = {"key_prefix": "checkout:cart:"}
    wrong_action = RemediationAction(
        id=uuid4(),
        incident_id=inc.id,
        investigation_run_id=run.id,
        hypothesis_id=hyp.id,
        action_type="flush_cache",
        target_service_id=checkout_svc.id,
        title="Flush cart cache",
        description="Ineffective action for DB pool leak.",
        parameters_json=params,
        parameters_sha256=compute_parameters_sha256(params),
        version=1,
        risk_level="medium",
        rollback_plan_json={"steps": ["cache warms naturally"]},
        expected_impact="Flush cache prefix",
        policy_validation_status="passed",
        policy_violations_json=[],
        status="pending_approval",
    )
    async with ops_env["session_factory"]() as db:
        db.add(wrong_action)
        db_inc = await db.get(Incident, inc.id)
        db_inc.status = "pending_approval"
        await db.commit()

    await client.post(
        f"/api/v1/remediations/{wrong_action.id}/approve",
        headers=approver_headers,
        json={
            "action_version": 1,
            "action_parameters_sha256": wrong_action.parameters_sha256,
            "rationale": "Testing ineffective fix",
        },
    )

    exec_resp = await client.post(
        f"/api/v1/remediations/{wrong_action.id}/execute",
        headers={**approver_headers, "Idempotency-Key": "wrong-exec-1"},
    )
    assert exec_resp.status_code == 200
    data = exec_resp.json()
    assert data["verification"]["status"] == "failed"
    assert data["incident_status"] == "investigating"

    calls = ops_env["spy_trigger"].calls
    assert any(
        c.incident_id == inc.id and c.trigger_reason == "failed_recovery" for c in calls
    )

    # Cannot re-execute without going through full approval cycle again
    re_exec = await client.post(
        f"/api/v1/remediations/{wrong_action.id}/execute",
        headers={**approver_headers, "Idempotency-Key": "wrong-exec-2"},
    )
    assert re_exec.status_code == 409
    assert re_exec.json()["error"]["code"] == "APPROVAL_REQUIRED"
