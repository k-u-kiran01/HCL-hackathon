from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_evaluation_harness_agent_and_manual_baseline(ops_env):
    client = ops_env["client"]
    approver_headers = {"Authorization": f"Bearer {ops_env['tokens']['approver']}"}

    # 1. Record manual baseline for SCN-01
    manual_resp = await client.post(
        "/api/v1/evaluations/run",
        headers=approver_headers,
        json={"scenario_ids": ["SCN-01"], "mode": "manual_baseline"},
    )
    assert manual_resp.status_code == 201
    manual_run = manual_resp.json()[0]
    assert manual_run["mode"] == "manual_baseline"
    assert manual_run["total_mttr_seconds"] == 1680

    # 2. Run real measured agent-assisted evaluation for SCN-01
    agent_resp = await client.post(
        "/api/v1/evaluations/run",
        headers=approver_headers,
        json={
            "scenario_ids": ["SCN-01"],
            "mode": "agent_assisted",
            "simulated_approval_wait_seconds": 15,
        },
    )
    assert agent_resp.status_code == 201
    agent_run = agent_resp.json()[0]
    assert agent_run["mode"] == "agent_assisted"
    assert agent_run["recovery_success"] is True
    assert agent_run["precision_at_1"] is True
    assert agent_run["rca_match_score"] >= 0.70
    assert agent_run["total_mttr_seconds"] >= 16

    # 3. Verify summary endpoint compares both modes accurately
    summary_resp = await client.get(
        "/api/v1/evaluations/summary", headers=approver_headers
    )
    assert summary_resp.status_code == 200
    summary = summary_resp.json()
    assert summary["total_runs"] == 2
    assert summary["manual_baseline_avg_mttr_seconds"] == 1680.0
    assert summary["agent_assisted_avg_mttr_seconds"] < 1680.0
    assert summary["overall_mttr_reduction_pct"] > 90.0
    assert summary["agent_precision_at_1_rate"] == 1.0
    assert summary["agent_recovery_success_rate"] == 1.0
