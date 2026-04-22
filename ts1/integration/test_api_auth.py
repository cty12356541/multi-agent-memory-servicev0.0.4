"""
Integration tests for Auth API endpoints (auth_routes.py).

Covers: POST /register, POST /login, GET /me, POST /refresh.
Uses the AuthService singleton to pre-register users for login/refresh tests.
"""

from __future__ import annotations

import pytest
import httpx

pytestmark = pytest.mark.asyncio


def _unique_username() -> str:
    """Generate a unique username for each test to avoid collisions."""
    import uuid
    return f"testuser_{uuid.uuid4().hex[:8]}"


def _unique_email() -> str:
    import uuid
    return f"test_{uuid.uuid4().hex[:8]}@example.com"


# ============================================================================
# POST /api/v1/auth/register
# ============================================================================


class TestRegister:
    async def test_register_200(self, client: httpx.AsyncClient):
        payload = {
            "username": _unique_username(),
            "email": _unique_email(),
            "password": "TestPass123!",
        }
        resp = await client.post("/api/v1/auth/register", json=payload)
        assert resp.status_code == 200
        body = resp.json()
        assert "tokens" in body
        assert "access_token" in body["tokens"]
        assert "refresh_token" in body["tokens"]
        assert "user" in body
        assert body["user"]["username"] == payload["username"]

    async def test_register_returns_token_type_bearer(self, client: httpx.AsyncClient):
        payload = {
            "username": _unique_username(),
            "email": _unique_email(),
            "password": "TestPass123!",
        }
        resp = await client.post("/api/v1/auth/register", json=payload)
        body = resp.json()
        assert body["tokens"]["token_type"] == "bearer"
        assert isinstance(body["tokens"]["expires_in"], int)

    async def test_register_duplicate_username_400(self, client: httpx.AsyncClient):
        uname = _unique_username()
        payload = {
            "username": uname,
            "email": _unique_email(),
            "password": "TestPass123!",
        }
        resp1 = await client.post("/api/v1/auth/register", json=payload)
        assert resp1.status_code == 200

        # Second with same username
        payload["email"] = _unique_email()
        resp2 = await client.post("/api/v1/auth/register", json=payload)
        assert resp2.status_code == 400

    async def test_register_missing_fields_422(self, client: httpx.AsyncClient):
        resp = await client.post("/api/v1/auth/register", json={})
        assert resp.status_code == 422


# ============================================================================
# POST /api/v1/auth/login
# ============================================================================


class TestLogin:
    async def test_login_200(self, client: httpx.AsyncClient):
        # Register first
        uname = _unique_username()
        email = _unique_email()
        password = "TestPass123!"
        await client.post(
            "/api/v1/auth/register",
            json={"username": uname, "email": email, "password": password},
        )

        # Login
        resp = await client.post(
            "/api/v1/auth/login",
            json={"username": uname, "password": password},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "tokens" in body
        assert "user" in body
        assert body["user"]["username"] == uname

    async def test_login_wrong_password_401(self, client: httpx.AsyncClient):
        uname = _unique_username()
        await client.post(
            "/api/v1/auth/register",
            json={"username": uname, "email": _unique_email(), "password": "CorrectPass1!"},
        )
        resp = await client.post(
            "/api/v1/auth/login",
            json={"username": uname, "password": "WrongPass1!"},
        )
        assert resp.status_code == 401

    async def test_login_nonexistent_user_401(self, client: httpx.AsyncClient):
        resp = await client.post(
            "/api/v1/auth/login",
            json={"username": "nonexistent_user_xyz", "password": "whatever"},
        )
        assert resp.status_code == 401

    async def test_login_missing_fields_422(self, client: httpx.AsyncClient):
        resp = await client.post("/api/v1/auth/login", json={})
        assert resp.status_code == 422


# ============================================================================
# GET /api/v1/auth/me
# ============================================================================


class TestMe:
    async def test_me_with_valid_token_200(self, client: httpx.AsyncClient):
        # Register to get a valid token
        resp = await client.post(
            "/api/v1/auth/register",
            json={
                "username": _unique_username(),
                "email": _unique_email(),
                "password": "TestPass123!",
            },
        )
        token = resp.json()["tokens"]["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        resp = await client.get("/api/v1/auth/me", headers=headers)
        assert resp.status_code == 200
        body = resp.json()
        assert "user_id" in body
        assert "username" in body

    async def test_me_without_token_403(self, client: httpx.AsyncClient):
        # HTTPBearer with auto_error=True returns 403 when no credentials
        resp = await client.get("/api/v1/auth/me")
        assert resp.status_code == 403

    async def test_me_with_expired_token_401(
        self, client: httpx.AsyncClient, expired_auth_headers
    ):
        resp = await client.get("/api/v1/auth/me", headers=expired_auth_headers)
        assert resp.status_code == 401

    async def test_me_with_invalid_token_401(self, client: httpx.AsyncClient):
        headers = {"Authorization": "Bearer invalid.token.here"}
        resp = await client.get("/api/v1/auth/me", headers=headers)
        assert resp.status_code in (401, 400)


# ============================================================================
# POST /api/v1/auth/refresh
# ============================================================================


class TestRefresh:
    async def test_refresh_200(self, client: httpx.AsyncClient):
        # Register and get refresh token
        resp = await client.post(
            "/api/v1/auth/register",
            json={
                "username": _unique_username(),
                "email": _unique_email(),
                "password": "TestPass123!",
            },
        )
        refresh_token = resp.json()["tokens"]["refresh_token"]

        resp = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh_token},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "tokens" in body
        assert "access_token" in body["tokens"]

    async def test_refresh_invalid_token_401(self, client: httpx.AsyncClient):
        resp = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": "invalid_refresh_token"},
        )
        assert resp.status_code == 401

    async def test_refresh_missing_field_422(self, client: httpx.AsyncClient):
        resp = await client.post("/api/v1/auth/refresh", json={})
        assert resp.status_code == 422
