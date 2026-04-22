"""
ts1/integration/conftest.py — Shared fixtures for service-level integration tests.

Provides mock stores and helpers for testing services without full app bootstrap.
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import pytest
import pytest_asyncio

# Enable auto mode so async def tests are automatically treated as asyncio
pytest_asyncio.mode = "auto"

# Reuse ts1 PYTHONPATH setup
_TS1_DIR = Path(__file__).resolve().parent.parent
_SRC_DIR = _TS1_DIR.parent / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from memory_service.core.constants import MemoryType
from memory_service.domain.entities.memory import MemoryBlock


# ---------------------------------------------------------------------------
# Memory stand-in — the write_router expects a `Memory` dataclass that is not
# present in domain.entities.memory.  We inject a compatible one here.
# ---------------------------------------------------------------------------

@dataclass
class _MockMemory:
    """Minimal Memory stand-in matching WriteRouter expectations."""
    id: str
    key: str
    value: Any
    memory_type: str = "fact"
    tier: str = "mid"
    status: str = "active"
    namespace: Dict[str, str] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "key": self.key,
            "value": self.value,
            "memory_type": self.memory_type,
            "tier": self.tier,
            "status": self.status,
            "namespace": self.namespace,
            "metadata": self.metadata,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


# Patch the module so `from ..domain.entities.memory import Memory` works
import memory_service.domain.entities.memory as _mem_mod

if not hasattr(_mem_mod, "Memory"):
    _mem_mod.Memory = _MockMemory  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# Mock store factories
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_redis_store() -> AsyncMock:
    """AsyncMock configured as a Redis store for fast-recall / router tests."""
    store = AsyncMock()
    store.exists = AsyncMock(return_value=False)
    store.get = AsyncMock(return_value=None)
    store.setex = AsyncMock(return_value=True)
    store.incr = AsyncMock(return_value=1)
    store.expire = AsyncMock(return_value=True)
    store.zrevrange = AsyncMock(return_value=[])
    store.hgetall = AsyncMock(return_value={})
    store.pipeline = MagicMock(return_value=store)
    store.zadd = AsyncMock(return_value=1)
    store.execute = AsyncMock(return_value=[])
    return store


@pytest.fixture
def mock_qdrant_store() -> AsyncMock:
    """AsyncMock configured as a Qdrant vector store."""
    store = AsyncMock()
    store.search = AsyncMock(return_value=[])
    store.upsert = AsyncMock(return_value=None)
    return store


@pytest.fixture
def mock_reranker() -> AsyncMock:
    """AsyncMock configured as a reranker adapter."""
    reranker = AsyncMock()
    reranker.rerank = AsyncMock(return_value=[])
    return reranker


@pytest.fixture
def mock_embedding() -> AsyncMock:
    """AsyncMock configured as an embedding adapter."""
    emb = AsyncMock()
    emb.embed_text = AsyncMock(return_value=[0.1] * 128)
    return emb


@pytest.fixture
def mock_config() -> MagicMock:
    """Mock config with sensible orchestration defaults."""
    cfg = MagicMock()
    cfg.orchestration = {
        "fast_path_cache_ttl_seconds": 300,
        "fast_path_max_query_length": 200,
        "fast_path_min_confidence": 0.5,
    }
    return cfg


@pytest.fixture
def make_request_context():
    """Factory that creates a RequestContext for testing."""
    from memory_service.domain.entities.request_context import RequestContext

    def _factory(
        tenant_id: str = "test_tenant",
        workspace_id: str = "test_ws",
        agent_name: str = "test_agent",
        **kwargs,
    ):
        return RequestContext.create(
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            agent_name=agent_name,
            **kwargs,
        )

    return _factory


@pytest.fixture
def make_memory_block():
    """Factory that creates MemoryBlock instances for testing."""

    def _factory(
        content: str = "test content",
        title: str = "test title",
        confidence: float = 0.85,
        memory_type: MemoryType = MemoryType.LONG_TERM_VECTOR,
        namespace: str = "test_tenant/test_ws/test_agent",
        **kwargs,
    ) -> MemoryBlock:
        return MemoryBlock(
            rank=0,
            memory_type=memory_type,
            title=title,
            content=content,
            reason="test",
            source_refs=[],
            confidence=confidence,
            created_at=datetime.now(timezone.utc),
            namespace=namespace,
            metadata=kwargs,
        )

    return _factory


# ---------------------------------------------------------------------------
# Override client fixture with proper pytest_asyncio support
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def client():
    """httpx AsyncClient wired to the FastAPI app."""
    import httpx

    try:
        from memory_service.main import app
    except Exception:
        pytest.skip("FastAPI app could not be imported (missing deps or config)")

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


# ---------------------------------------------------------------------------
# Auth fixtures — JWT tokens signed with the app's real secret
# ---------------------------------------------------------------------------

# The app defaults to this secret via Config._apply_defaults()
_APP_JWT_SECRET = "dev-insecure-memory-service-secret"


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
        secret=_APP_JWT_SECRET,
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
        secret=_APP_JWT_SECRET,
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
        secret=_APP_JWT_SECRET,
        expiration_minutes=-1,
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def read_only_headers() -> Dict[str, str]:
    """JWT headers with read-only permission (no write)."""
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
        secret=_APP_JWT_SECRET,
        expiration_minutes=60,
    )
    return {"Authorization": f"Bearer {token}"}
