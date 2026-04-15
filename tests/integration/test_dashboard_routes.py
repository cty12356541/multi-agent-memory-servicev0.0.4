from __future__ import annotations

import uuid
from uuid import uuid4
from fastapi.testclient import TestClient


def _new_user_for_dashboard():
    email = f"dash_{uuid4().hex[:8]}@example.com"
    return {
        "email": email,
        "password": "DashPass123!",
        "full_name": "Dashboard User",
    }


def _auth_headers_for(client: TestClient, payload: dict) -> tuple[str, dict]:
    reg = client.post("/api/v1/auth/register", json=payload)
    assert reg.status_code == 200
    email = payload["email"]
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": payload["password"]})
    assert resp.status_code == 200
    token = resp.json().get("access_token")
    return token, {"Authorization": f"Bearer {token}"}


def test_dashboard_overview_and_memory_and_requests(client: TestClient):
    payload = _new_user_for_dashboard()
    token, headers = _auth_headers_for(client, payload)

    # Overview
    resp = client.get("/api/v1/dashboard/overview", headers=headers)
    assert resp.status_code == 200
    # Requests
    resp2 = client.get("/api/v1/dashboard/requests", headers=headers)
    assert resp2.status_code == 200
    data = resp2.json()
    assert isinstance(data, dict)
    # Memory activity
    resp3 = client.get("/api/v1/dashboard/memory-activity", headers=headers)
    assert resp3.status_code == 200
