from __future__ import annotations

import uuid
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient


def _new_user_payload(email: str | None = None) -> dict:
    if email is None:
        email = f"user_{uuid4().hex[:8]}@example.com"
    return {
        "email": email,
        "password": "TestPassword123!",
        "full_name": "Test User",
    }


def _login(client: TestClient, email: str, password: str) -> tuple[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    data = resp.json()
    return data.get("access_token"), data.get("refresh_token")


def test_register(client: TestClient):
    payload = _new_user_payload()
    resp = client.post("/api/v1/auth/register", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert "access_token" in data and "refresh_token" in data
    assert "user" in data and data["user"].get("email") == payload["email"]


def test_register_duplicate(client: TestClient):
    payload = _new_user_payload()
    resp1 = client.post("/api/v1/auth/register", json=payload)
    assert resp1.status_code == 200
    resp2 = client.post("/api/v1/auth/register", json=payload)
    assert resp2.status_code == 400


def test_login_and_me_flow(client: TestClient):
    payload = _new_user_payload()
    reg = client.post("/api/v1/auth/register", json=payload)
    assert reg.status_code == 200
    email = payload["email"]
    password = payload["password"]
    access, refresh = _login(client, email, password)
    assert access
    # Access protected endpoint
    resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"})
    assert resp.status_code == 200
    me = resp.json()
    assert me.get("email") == email


def test_login_wrong_password(client: TestClient):
    payload = _new_user_payload()
    reg = client.post("/api/v1/auth/register", json=payload)
    assert reg.status_code == 200
    email = payload["email"]
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": "WrongPassword"})
    assert resp.status_code == 401


def test_refresh_and_me_with_new_token(client: TestClient):
    payload = _new_user_payload()
    reg = client.post("/api/v1/auth/register", json=payload)
    assert reg.status_code == 200
    email = payload["email"]
    password = payload["password"]
    access, refresh = _login(client, email, password)
    resp = client.post("/api/v1/auth/refresh", headers={"Authorization": f"Bearer {refresh}"})
    assert resp.status_code == 200
    data = resp.json()
    new_access = data.get("access_token")
    resp2 = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new_access}"})
    assert resp2.status_code == 200


def test_me_without_token(client: TestClient):
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code in (401, 403)
