"""
ts1/conftest.py — Shared pytest fixtures for test suite 1.

Provides:
- Real service connections (Redis, PostgreSQL, Qdrant, Neo4j) with polling
- Test data factories (MemCube, events, namespaces)
- Auth fixtures (JWT tokens via security.create_jwt / decode_jwt)
- httpx.AsyncClient wired to the FastAPI app
- Session-scoped cleanup

Environment variables (override via env or .env):
  TS1_REDIS_HOST / TS1_REDIS_PORT     (default localhost:6380)
  TS1_PG_HOST / TS1_PG_PORT           (default localhost:5433)
  TS1_QDRANT_HOST / TS1_QDRANT_PORT   (default localhost:6334)
  TS1_NEO4J_URI / TS1_NEO4J_USER / TS1_NEO4J_PASSWORD (default bolt://localhost:7688)
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, Generator

import pytest
import pytest_asyncio

pytest_asyncio.mode = "auto"

# ---------------------------------------------------------------------------
# PYTHONPATH setup — add <project-root>/src so `memory_service` resolves.
# ---------------------------------------------------------------------------
_TS1_DIR = Path(__file__).resolve().parent
_PROJECT_ROOT = _TS1_DIR.parent
_SRC_DIR = _PROJECT_ROOT / "src"

if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

# ---------------------------------------------------------------------------
# Test service connection defaults (matching docker-compose.yml.test)
# ---------------------------------------------------------------------------
_TS1_REDIS_HOST = os.getenv("TS1_REDIS_HOST", "localhost")
_TS1_REDIS_PORT = int(os.getenv("TS1_REDIS_PORT", "6380"))

_TS1_PG_HOST = os.getenv("TS1_PG_HOST", "localhost")
_TS1_PG_PORT = int(os.getenv("TS1_PG_PORT", "5433"))
_TS1_PG_USER = os.getenv("TS1_PG_USER", "memuser")
_TS1_PG_PASSWORD = os.getenv("TS1_PG_PASSWORD", "mempass")
_TS1_PG_DB = os.getenv("TS1_PG_DB", "memorydb")

_TS1_QDRANT_HOST = os.getenv("TS1_QDRANT_HOST", "localhost")
_TS1_QDRANT_PORT = int(os.getenv("TS1_QDRANT_PORT", "6334"))

_TS1_NEO4J_URI = os.getenv("TS1_NEO4J_URI", "bolt://localhost:7688")
_TS1_NEO4J_USER = os.getenv("TS1_NEO4J_USER", "neo4j")
_TS1_NEO4J_PASSWORD = os.getenv("TS1_NEO4J_PASSWORD", "testpassword")

# JWT secret for test auth fixtures — MUST match the app's dev default
# We get this from the app's config which reads from configs/ directory
try:
    from memory_service.core.config import get_config
    get_config.cache_clear()
    _TS1_JWT_SECRET = get_config().auth.jwt_secret
except Exception:
    _TS1_JWT_SECRET = os.getenv("AUTH_JWT_SECRET", os.getenv("TS1_JWT_SECRET", "dev-insecure-memory-service-secret"))

# Polling defaults
_POLL_TIMEOUT = 30  # seconds
_POLL_INTERVAL = 0.5  # seconds


def _poll_until_ready(check_fn, timeout: float = _POLL_TIMEOUT, interval: float = _POLL_INTERVAL):
    """Poll *check_fn* every *interval* seconds until it returns True or *timeout*."""
    deadline = time.monotonic() + timeout
    last_err = None
    while time.monotonic() < deadline:
        try:
            if check_fn():
                return True
        except Exception as exc:
            last_err = exc
        time.sleep(interval)
    raise ConnectionError(f"Service not ready after {timeout}s (last error: {last_err})")


# ==================== Session-scoped service fixtures ====================


@pytest.fixture(scope="session")
def redis_client():
    """Redis client connected to the test Redis on port 6380."""
    import redis as _redis

    client = _redis.Redis(
        host=_TS1_REDIS_HOST,
        port=_TS1_REDIS_PORT,
        db=0,
        decode_responses=True,
    )
    _poll_until_ready(lambda: client.ping())
    yield client
    try:
        client.flushdb()
        client.close()
    except Exception:
        pass


@pytest.fixture(scope="session")
def pg_pool():
    """asyncpg pool connected to the test PostgreSQL on port 5433."""
    import asyncpg

    async def _create():
        pool = await asyncpg.create_pool(
            host=_TS1_PG_HOST,
            port=_TS1_PG_PORT,
            user=_TS1_PG_USER,
            password=_TS1_PG_PASSWORD,
            database=_TS1_PG_DB,
            min_size=2,
            max_size=5,
        )
        return pool

    async def _dispose(pool):
        await pool.close()

    import asyncio

    loop = asyncio.new_event_loop()
    pool = loop.run_until_complete(_create())

    # Verify connectivity
    async def _check():
        async with pool.acquire() as conn:
            await conn.fetchval("SELECT 1")
        return True

    loop.run_until_complete(_check())

    yield pool
    loop.run_until_complete(_dispose(pool))
    loop.close()


@pytest.fixture(scope="session")
def qdrant_client():
    """Qdrant client connected to the test Qdrant on port 6334."""
    from qdrant_client import QdrantClient

    client = QdrantClient(
        host=_TS1_QDRANT_HOST, port=_TS1_QDRANT_PORT, prefer_grpc=True, check_compatibility=False
    )

    def _check():
        collections = client.get_collections()
        return collections is not None

    _poll_until_ready(_check)
    yield client
    try:
        client.close()
    except Exception:
        pass


@pytest.fixture(scope="session")
def neo4j_driver():
    """Neo4j driver connected to the test Neo4j on port 7688."""
    from neo4j import GraphDatabase

    driver = GraphDatabase.driver(
        _TS1_NEO4J_URI,
        auth=(_TS1_NEO4J_USER, _TS1_NEO4J_PASSWORD),
    )

    def _check():
        with driver.session() as session:
            session.run("RETURN 1")
        return True

    _poll_until_ready(_check)
    yield driver
    try:
        driver.close()
    except Exception:
        pass


# ==================== Test data factory fixtures ====================


@pytest.fixture
def make_memcube():
    """Factory fixture that builds a MemCube dict.

    Usage::

        def test_something(make_memcube):
            cube = make_memcube(text="custom text", mem_type="event")
    """
    from ts1.fixtures.data_factory import make_memcube_dict

    def _factory(**kwargs):
        return make_memcube_dict(**kwargs)

    return _factory


@pytest.fixture
def make_event():
    """Factory fixture that builds a mid-term log event dict."""
    from ts1.fixtures.data_factory import make_event_dict

    def _factory(**kwargs):
        return make_event_dict(**kwargs)

    return _factory


@pytest.fixture
def make_namespace():
    """Factory fixture that builds a namespace string."""
    from ts1.fixtures.data_factory import make_namespace

    def _factory(**kwargs):
        return make_namespace(**kwargs)

    return _factory


# ==================== Auth fixtures ====================


@pytest.fixture
def auth_headers() -> Dict[str, str]:
    """Valid JWT auth headers for a regular user (read_write permission)."""
    from memory_service.core.security import create_jwt

    token = create_jwt(
        payload={
            "sub": "test_user_001",
            "username": "testuser",
            "email": "test@example.com",
            "roles": ["user"],
            "permission": "read_write",
            "type": "access",
        },
        secret=_TS1_JWT_SECRET,
        expiration_minutes=60,
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def admin_headers() -> Dict[str, str]:
    """Valid JWT auth headers for an admin user."""
    from memory_service.core.security import create_jwt

    token = create_jwt(
        payload={
            "sub": "admin_001",
            "username": "admin",
            "email": "admin@example.com",
            "roles": ["admin", "user"],
            "permission": "admin",
            "type": "access",
        },
        secret=_TS1_JWT_SECRET,
        expiration_minutes=60,
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def expired_auth_headers() -> Dict[str, str]:
    """Expired JWT auth headers."""
    from memory_service.core.security import create_jwt

    token = create_jwt(
        payload={
            "sub": "expired_user",
            "username": "expired",
            "email": "expired@example.com",
            "roles": ["user"],
            "permission": "read_write",
            "type": "access",
        },
        secret=_TS1_JWT_SECRET,
        expiration_minutes=-1,
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def read_only_headers() -> Dict[str, str]:
    """JWT headers with read-only permission."""
    from memory_service.core.security import create_jwt

    token = create_jwt(
        payload={
            "sub": "readonly_user_001",
            "username": "readonly",
            "email": "readonly@example.com",
            "roles": ["user"],
            "permission": "read_only",
            "type": "access",
        },
        secret=_TS1_JWT_SECRET,
        expiration_minutes=60,
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def expired_token() -> str:
    """An expired JWT token (expired -1 minute ago) — returns bare token."""
    from memory_service.core.security import create_jwt

    token = create_jwt(
        payload={
            "sub": "expired_user",
            "username": "expired",
            "roles": ["user"],
        },
        secret=_TS1_JWT_SECRET,
        expiration_minutes=-1,
    )
    return token


# ==================== httpx AsyncClient fixture ====================


@pytest_asyncio.fixture
async def client():
    """httpx AsyncClient wired to the FastAPI app (ASGITransport — real app, not mocked)."""
    import httpx

    try:
        from memory_service.main import app
    except Exception:
        pytest.skip("FastAPI app could not be imported (missing deps or config)")

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


# ==================== Session cleanup ====================


@pytest.fixture(scope="session", autouse=True)
def _session_cleanup():
    """Session-scoped finalizer — runs once after all tests."""
    yield
    # Best-effort teardown for shared async clients to avoid
    # "Event loop is closed" warnings on interpreter shutdown.
    try:
        import asyncio
        from memory_service.stores.short_term.redis_store import RedisShortTermStore
        asyncio.run(RedisShortTermStore.close_shared())
    except Exception:
        pass

    try:
        from memory_service.stores import close_all_stores
        close_all_stores()
    except Exception:
        pass
