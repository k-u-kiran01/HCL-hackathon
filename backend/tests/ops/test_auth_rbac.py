from __future__ import annotations

import jwt
import pytest
from app.core.config import settings
from tests.ops.conftest import seed_rca_ready_incident


@pytest.mark.asyncio
async def test_login_and_me(ops_env):
    client = ops_env["client"]

    # Wrong password -> 401
    bad_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "approver@warroom.local", "password": "wrong"},
    )
    assert bad_resp.status_code == 401
    assert bad_resp.json()["error"]["code"] == "INVALID_CREDENTIALS"

    # Valid login -> 200 with bearer JWT
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "approver@warroom.local", "password": "warroom123"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["token_type"] == "bearer"
    assert data["user"]["role"] == "approver"

    # /me via Bearer header
    me_resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {data['access_token']}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "approver@warroom.local"

    # /me via ?token= query param (for SSE)
    me_query = await client.get(f"/api/v1/auth/me?token={data['access_token']}")
    assert me_query.status_code == 200


@pytest.mark.asyncio
async def test_expired_and_invalid_tokens_rejected(ops_env):
    client = ops_env["client"]
    user = ops_env["users"]["viewer"]

    expired_token = jwt.encode(
        {"sub": str(user.id), "email": user.email, "role": "viewer", "exp": 1},
        settings.JWT_SECRET_KEY,
        algorithm="HS256",
    )
    resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "TOKEN_EXPIRED"

    missing_resp = await client.get("/api/v1/auth/me")
    assert missing_resp.status_code == 401


@pytest.mark.asyncio
async def test_rbac_enforcement_across_roles(ops_env):
    client = ops_env["client"]
    tokens = ops_env["tokens"]
    inc, _, _ = await seed_rca_ready_incident(
        ops_env["session_factory"], ops_env["services"]["checkout-service"]
    )

    # Viewer cannot propose remediation -> 403
    v_propose = await client.post(
        f"/api/v1/incidents/{inc.id}/remediations/propose",
        headers={"Authorization": f"Bearer {tokens['viewer']}"},
    )
    assert v_propose.status_code == 403
    assert v_propose.json()["error"]["code"] == "FORBIDDEN"

    # Responder CAN propose remediation -> 201
    r_propose = await client.post(
        f"/api/v1/incidents/{inc.id}/remediations/propose",
        headers={"Authorization": f"Bearer {tokens['responder']}"},
    )
    assert r_propose.status_code == 201
    action = r_propose.json()[0]

    # Viewer and Responder CANNOT approve, reject, or execute -> 403
    for low_role in ("viewer", "responder"):
        headers = {"Authorization": f"Bearer {tokens[low_role]}"}
        app_resp = await client.post(
            f"/api/v1/remediations/{action['id']}/approve",
            headers=headers,
            json={
                "action_version": action["version"],
                "action_parameters_sha256": action["parameters_sha256"],
                "rationale": "Attempting unauthorized approval",
            },
        )
        assert app_resp.status_code == 403

        rej_resp = await client.post(
            f"/api/v1/remediations/{action['id']}/reject",
            headers=headers,
            json={"rationale": "Attempting unauthorized rejection"},
        )
        assert rej_resp.status_code == 403

        exec_resp = await client.post(
            f"/api/v1/remediations/{action['id']}/execute",
            headers={**headers, "Idempotency-Key": f"idem-{low_role}"},
        )
        assert exec_resp.status_code == 403
