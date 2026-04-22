"""
Integration tests for Admin API endpoints (admin_routes.py).

Covers: GET /admin/users, PATCH roles, PATCH status, POST api-keys.
All endpoints require admin JWT.
"""

from __future__ import annotations

import pytest
import httpx

pytestmark = pytest.mark.asyncio

from memory_service.api.dependencies import get_auth_service


# Helper: register a user via AuthService directly and return user_id
def _register_user_via_service(username: str, email: str, password: str = "TestPass123!") -> str:
    auth_svc = get_auth_service()
    user = auth_svc.register_user(username, email, password)
    return user.user_id


class TestAdminListUsers:
    async def test_list_users_200(self, client: httpx.AsyncClient, admin_headers):
        resp = await client.get("/api/v1/admin/users", headers=admin_headers)
        assert resp.status_code == 200
        body = resp.json()
        assert "items" in body
        assert "total" in body
        assert isinstance(body["items"], list)

    async def test_list_users_pagination(self, client: httpx.AsyncClient, admin_headers):
        resp = await client.get(
            "/api/v1/admin/users",
            params={"skip": 0, "limit": 5},
            headers=admin_headers,
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["skip"] == 0
        assert body["limit"] == 5

    async def test_list_users_no_auth_401(self, client: httpx.AsyncClient):
        resp = await client.get("/api/v1/admin/users")
        assert resp.status_code == 401

    async def test_list_users_non_admin_403(self, client: httpx.AsyncClient, auth_headers):
        resp = await client.get("/api/v1/admin/users", headers=auth_headers)
        assert resp.status_code == 403


class TestAdminUpdateRoles:
    async def test_update_roles_200(self, client: httpx.AsyncClient, admin_headers):
        import uuid
        uid = _register_user_via_service(
            f"roleusr_{uuid.uuid4().hex[:6]}",
            f"role_{uuid.uuid4().hex[:6]}@test.com",
        )
        resp = await client.patch(
            f"/api/v1/admin/users/{uid}/roles",
            json={"roles": ["user", "editor"]},
            headers=admin_headers,
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert "editor" in body["user"]["roles"]

    async def test_update_roles_no_auth_401(self, client: httpx.AsyncClient):
        resp = await client.patch(
            "/api/v1/admin/users/fake_id/roles",
            json={"roles": ["admin"]},
        )
        assert resp.status_code == 401


class TestAdminUpdateStatus:
    async def test_update_status_200(self, client: httpx.AsyncClient, admin_headers):
        import uuid
        uid = _register_user_via_service(
            f"statususr_{uuid.uuid4().hex[:6]}",
            f"status_{uuid.uuid4().hex[:6]}@test.com",
        )
        resp = await client.patch(
            f"/api/v1/admin/users/{uid}/status",
            json={"is_active": False},
            headers=admin_headers,
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert body["user"]["is_active"] is False

    async def test_update_status_no_auth_401(self, client: httpx.AsyncClient):
        resp = await client.patch(
            "/api/v1/admin/users/fake_id/status",
            json={"is_active": True},
        )
        assert resp.status_code == 401


class TestAdminCreateApiKey:
    async def test_create_api_key_200(self, client: httpx.AsyncClient, admin_headers):
        import uuid
        uid = _register_user_via_service(
            f"apikeyusr_{uuid.uuid4().hex[:6]}",
            f"apikey_{uuid.uuid4().hex[:6]}@test.com",
        )
        resp = await client.post(
            f"/api/v1/admin/users/{uid}/api-keys",
            json={"key_name": "test-key", "token_permission": "read_write"},
            headers=admin_headers,
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "key_id" in body
        assert "api_key" in body
        assert body["api_key"].startswith("sk_")

    async def test_create_api_key_no_auth_401(self, client: httpx.AsyncClient):
        resp = await client.post(
            "/api/v1/admin/users/fake_id/api-keys",
            json={"key_name": "test"},
        )
        assert resp.status_code == 401
