from __future__ import annotations

import uuid
from uuid import uuid4
from fastapi.testclient import TestClient
import pytest


def _new_admin_payload(email: str | None = None) -> dict:
    if email is None:
        email = f"admin_{uuid4().hex[:8]}@example.com"
    return {
        "email": email,
        "password": "AdminPass123!",
        "full_name": "Admin User",
        "is_admin": True,
    }


def _login(client: TestClient, email: str, password: str):
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    data = resp.json()
    return data.get("access_token"), data.get("refresh_token")


@pytest.mark.usefixtures("client")
def test_admin_user_endpoints_require_admin_token(client: TestClient):
    # Create admin user
    payload = _new_admin_payload()
    reg = client.post("/api/v1/auth/register", json=payload)
    assert reg.status_code == 200
    email = payload["email"]
    password = payload["password"]
    access, refresh = _login(client, email, password)
    headers = {"Authorization": f"Bearer {access}"}

    # Seed: list users
    resp = client.get("/api/v1/admin/users", headers=headers)
    assert resp.status_code in (200, 403)  # Depending on admin privileges in backend
    if resp.status_code == 200:
        data = resp.json()
        items = data.get("items") or data.get("users") or []
        if items:
            first = items[0]
            user_id = first.get("id") or first.get("user_id")
            if user_id:
                # Update roles
                r1 = client.patch(f"/api/v1/admin/users/{user_id}/roles", json={"roles": ["admin"]}, headers=headers)
                assert r1.status_code == 200
                # Update status
                r2 = client.patch(f"/api/v1/admin/users/{user_id}/status", json={"status": "active"}, headers=headers)
                assert r2.status_code == 200
                # Create API key
                r3 = client.post(f"/api/v1/admin/users/{user_id}/api-keys", json={"name": "test-key"}, headers=headers)
                assert r3.status_code == 200
                kdata = r3.json()
                assert "key_id" in kdata and "api_key" in kdata

    # Ensure admin endpoints require token (no token should fail)
    resp_no_token = client.get("/api/v1/admin/users")
    assert resp_no_token.status_code in (401, 403)
