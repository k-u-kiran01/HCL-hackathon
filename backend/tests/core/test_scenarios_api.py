"""Integration tests for all synthetic incident scenarios (SCN-01..SCN-04, SCN-01-R)."""

from httpx import AsyncClient
import pytest


@pytest.mark.asyncio
async def test_list_scenarios(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/scenarios")
    assert resp.status_code == 200
    ids = {item["scenario_id"] for item in resp.json()}
    assert ids == {"SCN-01", "SCN-01-R", "SCN-02", "SCN-03", "SCN-04"}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("scenario_id", "expected_primary", "expected_correlated_events"),
    [
        ("SCN-01", "checkout-service", 4),
        ("SCN-02", "payment-gateway-proxy", 3),
        ("SCN-03", "inventory-service", 3),
        ("SCN-04", "auth-service", 3),
        ("SCN-01-R", "checkout-service", 4),
    ],
)
async def test_trigger_scenario_correlates_signals_and_filters_distractor(
    client: AsyncClient,
    scenario_id: str,
    expected_primary: str,
    expected_correlated_events: int,
) -> None:
    resp = await client.post(
        f"/api/v1/scenarios/{scenario_id}/trigger",
        json={"auto_investigate": True, "reset_sandbox": True},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["scenario_id"] == scenario_id
    assert data["incident_id"] is not None
    assert data["investigation_run_id"] is not None

    # Verify exactly 1 incident was created for this scenario
    inc_list = await client.get("/api/v1/incidents")
    assert inc_list.status_code == 200
    assert inc_list.json()["total"] == 1

    inc_id = data["incident_id"]
    detail = await client.get(f"/api/v1/incidents/{inc_id}")
    assert detail.status_code == 200
    detail_json = detail.json()
    assert detail_json["primary_service_name"] == expected_primary
    assert detail_json["severity"] == "sev1"
    assert detail_json["summary_counts"]["events_count"] == expected_correlated_events

    events_resp = await client.get(f"/api/v1/incidents/{inc_id}/events")
    assert events_resp.status_code == 200
    assert events_resp.json()["total"] == expected_correlated_events
