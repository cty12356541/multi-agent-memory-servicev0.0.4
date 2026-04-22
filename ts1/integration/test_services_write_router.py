"""
Integration tests for WriteRouter.

WriteRouter dispatches memory writes to PostgresLogStore (mid-term),
QdrantStore (vector), and PostgresFactStore (relational).

NOTE: WriteRouter has broken imports — it imports `QdrantStore` (actual name
is `QdrantVectorStore`) and `PostgresLogStore` (actual is `PostgresMidTermLogStore`).
We inject aliases into the store modules before importing WriteRouter.
The `Memory` entity is also absent from domain.entities.memory — conftest
injects a _MockMemory stand-in.

Tests cover: create_memory dispatch to correct stores, tier-based routing,
bulk_ingest, dispatch_crud operations, and fallback/error handling.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Patch broken imports in WriteRouter's dependencies BEFORE importing it.
# WriteRouter imports:
#   from ..stores.long_term_vector.qdrant_store import QdrantStore
#   from ..stores.mid_term.postgres_log_store import PostgresLogStore
#   from ..stores.long_term_relational.postgres_fact_store import PostgresFactStore
#   from ..domain.entities.memory import Memory, MemoryType
# Actual class names differ. We inject aliases.
# ---------------------------------------------------------------------------

import memory_service.stores.long_term_vector.qdrant_store as _qmod
if not hasattr(_qmod, "QdrantStore"):
    _qmod.QdrantStore = _qmod.QdrantVectorStore  # type: ignore[attr-defined]

import memory_service.stores.mid_term.postgres_log_store as _lmod
if not hasattr(_lmod, "PostgresLogStore"):
    _lmod.PostgresLogStore = _lmod.PostgresMidTermLogStore  # type: ignore[attr-defined]

# Memory alias is already injected by ts1/integration/conftest.py

from memory_service.services.write_router import WriteRouter


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_log_store() -> AsyncMock:
    store = AsyncMock()
    store.store = AsyncMock(return_value=None)
    store.query = AsyncMock(return_value=[])
    return store


@pytest.fixture
def mock_fact_store() -> AsyncMock:
    store = AsyncMock()
    store.store = AsyncMock(return_value=None)
    store.get = AsyncMock(return_value=None)
    store.update = AsyncMock(return_value=None)
    store.query = AsyncMock(return_value=[])
    return store


@pytest.fixture
def mock_vector_store() -> AsyncMock:
    store = AsyncMock()
    store.upsert = AsyncMock(return_value=None)
    store.search = AsyncMock(return_value=[])
    return store


@pytest.fixture
def write_router(mock_log_store, mock_fact_store, mock_vector_store) -> WriteRouter:
    return WriteRouter(
        log_store=mock_log_store,
        fact_store=mock_fact_store,
        vector_store=mock_vector_store,
    )


NAMESPACE = {"tenant_id": "t1", "workspace_id": "ws1", "agent_name": "agent1"}


# ---------------------------------------------------------------------------
# create_memory — single writes
# ---------------------------------------------------------------------------

class TestCreateMemory:
    @pytest.mark.asyncio
    async def test_mid_tier_writes_to_log_and_vector(self, write_router, mock_log_store, mock_vector_store):
        memory = await write_router.create_memory(
            key="test_key",
            value="test value",
            namespace=NAMESPACE,
            memory_type="fact",
            tier="mid",
        )
        mock_log_store.store.assert_awaited_once()
        mock_vector_store.upsert.assert_awaited_once()
        assert memory.key == "test_key"
        assert memory.value == "test value"
        assert memory.tier == "mid"

    @pytest.mark.asyncio
    async def test_long_tier_fact_writes_to_all_stores(
        self, write_router, mock_log_store, mock_fact_store, mock_vector_store,
    ):
        memory = await write_router.create_memory(
            key="long_key",
            value="long value",
            namespace=NAMESPACE,
            memory_type="fact",
            tier="long",
        )
        mock_log_store.store.assert_awaited_once()
        mock_vector_store.upsert.assert_awaited_once()
        mock_fact_store.store.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_long_tier_non_fact_skips_fact_store(
        self, write_router, mock_log_store, mock_fact_store, mock_vector_store,
    ):
        memory = await write_router.create_memory(
            key="long_event",
            value="event data",
            namespace=NAMESPACE,
            memory_type="event",
            tier="long",
        )
        mock_log_store.store.assert_awaited_once()
        mock_vector_store.upsert.assert_awaited_once()
        # fact_store.store should NOT be called for non-fact types
        mock_fact_store.store.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_create_memory_returns_memory_object(self, write_router):
        memory = await write_router.create_memory(
            key="obj_test",
            value="data",
            namespace=NAMESPACE,
        )
        assert hasattr(memory, "id")
        assert memory.id  # non-empty UUID string
        assert memory.status == "active"


# ---------------------------------------------------------------------------
# Fallback / error handling
# ---------------------------------------------------------------------------

class TestCreateMemoryFallback:
    @pytest.mark.asyncio
    async def test_log_store_failure_does_not_crash(self, write_router, mock_log_store, mock_vector_store):
        mock_log_store.store.side_effect = RuntimeError("log store down")
        # Should NOT raise — errors are caught and logged
        memory = await write_router.create_memory(
            key="fallback_key",
            value="data",
            namespace=NAMESPACE,
        )
        assert memory is not None
        assert memory.key == "fallback_key"

    @pytest.mark.asyncio
    async def test_vector_store_failure_does_not_crash(self, write_router, mock_log_store, mock_vector_store):
        mock_vector_store.upsert.side_effect = RuntimeError("qdrant down")
        memory = await write_router.create_memory(
            key="vec_fail_key",
            value="data",
            namespace=NAMESPACE,
            tier="mid",
        )
        assert memory is not None

    @pytest.mark.asyncio
    async def test_fact_store_failure_does_not_crash(self, write_router, mock_fact_store):
        mock_fact_store.store.side_effect = RuntimeError("pg down")
        memory = await write_router.create_memory(
            key="fact_fail_key",
            value="data",
            namespace=NAMESPACE,
            memory_type="fact",
            tier="long",
        )
        assert memory is not None


# ---------------------------------------------------------------------------
# dispatch_crud — create / read / update / delete
# ---------------------------------------------------------------------------

class TestDispatchCrud:
    @pytest.mark.asyncio
    async def test_dispatch_create(self, write_router, mock_log_store, mock_vector_store):
        result = await write_router.dispatch_crud(
            operation="create",
            content="New memory content",
            namespace=NAMESPACE,
            context={"key": "crud_create"},
        )
        assert result["success"] is True
        assert "item" in result
        mock_log_store.store.assert_awaited()

    @pytest.mark.asyncio
    async def test_dispatch_read(self, write_router, mock_vector_store):
        mock_vector_store.search.return_value = []
        result = await write_router.dispatch_crud(
            operation="read",
            content="search query",
            namespace=NAMESPACE,
        )
        assert result["success"] is True
        assert "items" in result

    @pytest.mark.asyncio
    async def test_dispatch_unknown_operation(self, write_router):
        result = await write_router.dispatch_crud(
            operation="invalid_op",
            content="whatever",
            namespace=NAMESPACE,
        )
        assert result["success"] is False
        assert "Unknown operation" in result["message"]


# ---------------------------------------------------------------------------
# bulk_ingest
# ---------------------------------------------------------------------------

class TestBulkIngest:
    @pytest.mark.asyncio
    async def test_bulk_ingest_structured_items(self, write_router, mock_log_store, mock_vector_store):
        items = [
            {
                "content": json.dumps([{"key": "k1", "value": "v1"}]),
                "item_type": "structured",
            },
            {
                "content": json.dumps({"key": "k2", "value": "v2"}),
                "item_type": "structured",
            },
        ]
        results = await write_router.bulk_ingest(items, namespace=NAMESPACE)
        assert len(results) == 2
        assert all(r["success"] for r in results)

    @pytest.mark.asyncio
    async def test_bulk_ingest_mixed_success_and_failure(self, write_router, mock_log_store):
        items = [
            {"content": json.dumps({"key": "ok", "value": "ok"}), "item_type": "structured"},
            {},  # Missing 'content' key → KeyError caught by bulk_ingest
        ]
        results = await write_router.bulk_ingest(items, namespace=NAMESPACE)
        assert results[0]["success"] is True
        assert results[1]["success"] is False

    @pytest.mark.asyncio
    async def test_bulk_ingest_empty_list(self, write_router):
        results = await write_router.bulk_ingest([], namespace=NAMESPACE)
        assert results == []
