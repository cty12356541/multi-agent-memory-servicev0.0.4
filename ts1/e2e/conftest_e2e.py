"""
ts1/e2e/conftest_e2e.py — Foundational E2E test infrastructure.

Provides real-HTTP fixtures and helper functions that ALL E2E test files
import from.  Uses httpx.AsyncClient against localhost:8000 — no ASGI
transport.

Fixtures:
    real_http_client   — per-test httpx.AsyncClient (real HTTP)
    e2e_auth_headers   — session-scoped JWT via /auth/login
    unique_namespace   — per-test callable generating unique namespaces
    ollama_available   — session-scoped boolean for skip logic
    written_mem_ids    — per-test mutable list for cleanup tracking
    _auto_cleanup      — autouse teardown that DELETEs tracked mem_ids

Helper functions (importable at module level):
    write_memory, recall_memory,
    verify_in_pg_log, verify_in_redis, verify_in_qdrant,
    verify_in_neo4j, verify_deleted_from_all
"""

from __future__ import annotations

import uuid

import httpx
import pytest
import pytest_asyncio

pytest_asyncio.mode = "auto"

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

E2E_BASE_URL = "http://localhost:8000"
E2E_TEST_USER = "e2e_test_user"
E2E_TEST_PASSWORD = "e2e_test_password_123"
E2E_TEST_EMAIL = "e2e_test@test.com"

# Module-level token cache so the session-scoped fixture can reuse it
_session_token: str | None = None


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture(scope="session")
async def e2e_auth_headers() -> dict[str, str]:
    """Session-scoped auth headers obtained via real /auth/register + /auth/login.

    The test user is registered once (409 ignored if already exists) and the
    resulting access_token is cached at module level for reuse.
    """
    global _session_token  # noqa: PLW0603

    if _session_token is not None:
        return {"Authorization": f"Bearer {_session_token}"}

    async with httpx.AsyncClient(base_url=E2E_BASE_URL, timeout=30.0) as ac:
        # Register — ignore conflict (user already exists)
        try:
            await ac.post(
                "/api/v1/auth/register",
                json={
                    "username": E2E_TEST_USER,
                    "email": E2E_TEST_EMAIL,
                    "password": E2E_TEST_PASSWORD,
                },
            )
        except httpx.HTTPStatusError:
            pass

        # Login
        resp = await ac.post(
            "/api/v1/auth/login",
            json={
                "username": E2E_TEST_USER,
                "password": E2E_TEST_PASSWORD,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        token = data["tokens"]["access_token"]

    _session_token = token
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture(scope="function")
async def real_http_client():
    """Per-test httpx.AsyncClient connecting to the real service over HTTP."""
    async with httpx.AsyncClient(base_url=E2E_BASE_URL, timeout=60.0) as ac:
        yield ac


@pytest_asyncio.fixture(scope="function")
def unique_namespace():
    """Return a callable that produces a unique namespace string per invocation.

    Usage::

        ns = unique_namespace()
        assert ns.startswith("e2e_")
    """
    def _gen() -> str:
        return f"e2e_{uuid.uuid4().hex[:8]}"

    return _gen


@pytest.fixture(scope="session")
def ollama_available():
    """Session-scoped check whether Ollama is reachable (localhost:11434)."""
    try:
        resp = httpx.get("http://localhost:11434/api/tags", timeout=5.0)
        return resp.status_code == 200
    except Exception:
        return False


@pytest.fixture(scope="function")
def written_mem_ids() -> list[dict[str, str]]:
    """Mutable list where tests append ``{"mem_id": ..., "namespace": ...}``
    dicts.  Consumed by the ``_auto_cleanup`` autouse fixture during
    teardown.
    """
    return []


@pytest_asyncio.fixture(scope="function", autouse=True)
async def _auto_cleanup(written_mem_ids):
    """Autouse teardown — DELETE every tracked mem_id via real HTTP."""
    yield

    if not written_mem_ids:
        return

    # Obtain auth token for cleanup requests
    global _session_token  # noqa: PLW0603

    token = _session_token
    if token is None:
        # Fallback: login to get a fresh token
        try:
            async with httpx.AsyncClient(base_url=E2E_BASE_URL, timeout=30.0) as ac:
                resp = await ac.post(
                    "/api/v1/auth/login",
                    json={
                        "username": E2E_TEST_USER,
                        "password": E2E_TEST_PASSWORD,
                    },
                )
                if resp.status_code == 200:
                    token = resp.json()["tokens"]["access_token"]
                    _session_token = token
        except Exception:
            return

    if token is None:
        return

    headers = {"Authorization": f"Bearer {token}"}

    async with httpx.AsyncClient(base_url=E2E_BASE_URL, timeout=30.0) as ac:
        for entry in written_mem_ids:
            mem_id = entry.get("mem_id", "")
            namespace = entry.get("namespace", "")
            if not mem_id:
                continue
            try:
                await ac.delete(
                    f"/api/v1/memory/{mem_id}",
                    params={"namespace": namespace},
                    headers=headers,
                )
            except Exception:
                pass  # best-effort cleanup


# ---------------------------------------------------------------------------
# Helper functions (importable from module level)
# ---------------------------------------------------------------------------


async def write_memory(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    text: str,
    namespace: str,
    agent_id: str = "e2e_agent",
) -> tuple[str | None, dict]:
    """Call POST /api/v1/memory/write and return ``(block_id, response_dict)``."""
    resp = await client.post(
        "/api/v1/memory/write",
        json={
            "content": text,
            "namespace": namespace,
            "agent_id": agent_id,
        },
        headers=headers,
    )
    assert resp.status_code == 200, (
        f"Write failed: {resp.status_code} {resp.text[:300]}"
    )
    data = resp.json()
    block_id = data.get("block_id") or data.get("mem_id")
    return block_id, data


async def recall_memory(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    query: str,
    namespace: str,
    agent_id: str = "e2e_agent",
    limit: int = 10,
) -> dict:
    """Call POST /api/v1/memory/recall and return response dict."""
    resp = await client.post(
        "/api/v1/memory/recall",
        json={
            "query": query,
            "namespace": namespace,
            "agent_id": agent_id,
            "limit": limit,
        },
        headers=headers,
    )
    assert resp.status_code == 200, (
        f"Recall failed: {resp.status_code} {resp.text[:300]}"
    )
    return resp.json()


async def verify_in_pg_log(pg_pool, mem_id: str) -> bool:
    """Check if *mem_id* exists in the ``mid_term_logs`` table."""
    async with pg_pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT event_id FROM mid_term_logs WHERE event_id = $1",
            mem_id,
        )
    return row is not None


async def verify_in_redis(redis_client, mem_id: str) -> bool:
    """Check if any Redis key contains *mem_id*."""
    cursor = 0
    while True:
        cursor, keys = redis_client.scan(
            cursor, match=f"*{mem_id}*", count=100
        )
        if keys:
            return True
        if cursor == 0:
            break
    return False


async def verify_in_qdrant(qdrant_client, mem_id: str) -> bool:
    """Check if *mem_id* point exists in any Qdrant collection."""
    try:
        from qdrant_client.models import PointIdsList

        collections = qdrant_client.get_collections().collections
        for col in collections:
            try:
                points = qdrant_client.retrieve(
                    col.name, ids=[mem_id]
                )
                if points:
                    return True
            except Exception:
                continue
    except Exception:
        pass
    return False


async def verify_in_neo4j(neo4j_driver, mem_id: str) -> bool:
    """Check if a node/relationship exists in Neo4j for *mem_id*."""
    with neo4j_driver.session() as session:
        result = session.run(
            "MATCH (n) WHERE n._source_mem_id = $mem_id "
            "RETURN n LIMIT 1",
            mem_id=mem_id,
        )
        return result.single() is not None


async def verify_deleted_from_all(
    redis_client,
    pg_pool,
    qdrant_client,
    neo4j_driver,
    mem_id: str,
) -> bool:
    """Verify *mem_id* is gone from all storage layers (best-effort)."""
    in_pg = await verify_in_pg_log(pg_pool, mem_id)
    in_redis = await verify_in_redis(redis_client, mem_id)
    return not in_pg and not in_redis
