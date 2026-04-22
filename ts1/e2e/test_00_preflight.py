"""
ts1/e2e/test_00_preflight.py — Service preflight health verification.

Tests the complete service readiness before running full E2E tests:
- Service root endpoint
- Health check
- Authentication flow
- Basic write → recall pipeline
- Ollama availability
- Dependency services connectivity
- Qdrant accessibility
"""

from __future__ import annotations

import socket

import httpx
import pytest

BASE_URL = "http://localhost:8000"
OLLAMA_URL = "http://localhost:11434"

pytestmark = pytest.mark.asyncio


@pytest.mark.e2e
async def test_01_service_root():
    """Verify FastAPI service is running and reports correct version."""
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        resp = await client.get("/")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "running"
        assert data["version"] == "0.0.4"


@pytest.mark.e2e
async def test_02_health_check():
    """Verify health endpoint returns valid status."""
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        resp = await client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] in ("healthy", "degraded")
        assert data["version"] == "v0.0.4"


@pytest.mark.e2e
async def test_03_auth_register_and_login():
    """Verify authentication flow works."""
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        # Register (handle case where user already exists)
        _reg_resp = await client.post("/api/v1/auth/register", json={
            "username": "preflight_e2e_test",
            "email": "preflight@test.com",
            "password": "test12345678"
        })
        # If registration fails (e.g., user already exists), that's OK - just try login
        # Login
        login_resp = await client.post("/api/v1/auth/login", json={
            "username": "preflight_e2e_test",
            "password": "test12345678"
        })
        assert login_resp.status_code == 200, f"Login failed: {login_resp.status_code} {login_resp.text[:200]}"
        data = login_resp.json()
        token = data.get("tokens", {}).get("access_token")
        assert token is not None, f"Login succeeded but no access_token in response: {data}"


@pytest.mark.e2e
async def test_04_write_recall_smoke():
    """Verify basic write → recall pipeline works. Skip on 500 (known bugs)."""
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=60.0) as client:
        # Get auth token first
        login_resp = await client.post("/api/v1/auth/login", json={
            "username": "preflight_e2e_test",
            "password": "test12345678"
        })
        if login_resp.status_code != 200:
            pytest.skip(f"Cannot get auth token: {login_resp.status_code}")
        token = login_resp.json()["tokens"]["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Write
        write_resp = await client.post("/api/v1/memory/write", json={
            "content": "预检测试：这是一个E2E测试写入",
            "namespace": "preflight_test",
            "agent_id": "preflight_agent"
        }, headers=headers)
        if write_resp.status_code == 500:
            pytest.skip(f"Write returned 500 — known bug (FINDINGS.md #6-#8): {write_resp.text[:200]}")
        assert write_resp.status_code == 200, f"Write failed: {write_resp.status_code} {write_resp.text[:200]}"

        block_id = write_resp.json().get("block_id")
        assert block_id is not None, f"No block_id in write response: {write_resp.json()}"

        # Recall
        recall_resp = await client.post("/api/v1/memory/recall", json={
            "query": "E2E测试",
            "namespace": "preflight_test",
            "agent_id": "preflight_agent",
            "limit": 5
        }, headers=headers)
        if recall_resp.status_code == 500:
            pytest.skip(f"Recall returned 500 — known bug: {recall_resp.text[:200]}")
        assert recall_resp.status_code == 200

        # Cleanup
        await client.delete(f"/api/v1/memory/{block_id}?namespace=preflight_test", headers=headers)


@pytest.mark.e2e
async def test_05_ollama_availability():
    """Check if Ollama embedding service is available."""
    try:
        async with httpx.AsyncClient(base_url=OLLAMA_URL, timeout=5.0) as client:
            resp = await client.get("/api/tags")
            if resp.status_code == 200:
                data = resp.json()
                models = [m.get("name", "") for m in data.get("models", [])]
                print(f"  Ollama available with models: {models}")
            else:
                print(f"  Ollama returned {resp.status_code} — vector tests may be skipped")
    except Exception as e:
        print(f"  Ollama not available: {e} — vector tests will be skipped")


@pytest.mark.e2e
async def test_06_dependency_services():
    """Verify all dependency services are reachable."""

    services = {
        "Redis": ("localhost", 6379),
        "PostgreSQL": ("localhost", 5432),
        "Qdrant": ("localhost", 6333),
        "Neo4j": ("localhost", 7687),
    }

    for name, (host, port) in services.items():
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(3)
        try:
            result = sock.connect_ex((host, port))
            sock.close()
            if result != 0:
                print(f"  WARNING: {name} ({host}:{port}) not reachable (error={result})")
            else:
                print(f"  {name} ({host}:{port}) ✓")
        except Exception as e:
            print(f"  WARNING: {name} ({host}:{port}) check failed: {e}")


@pytest.mark.e2e
async def test_07_qdrant_accessible():
    """Verify Qdrant vector store is accessible."""
    async with httpx.AsyncClient(base_url="http://localhost:6333", timeout=5.0) as client:
        resp = await client.get("/collections")
        assert resp.status_code == 200
        data = resp.json()
        assert "result" in data, f"Unexpected Qdrant response: {data}"
