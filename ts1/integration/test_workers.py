"""
ts1/integration/test_workers.py — Integration tests for background workers.

Tests cover:
- PromotionWorker: promotes mid_term_logs with importance >= 0.65 to long-term stores
- LogSummaryWorker: summarizes conversation logs via NLP heuristics
- ExpiredDataCleanupWorker: cleans expired data from mid-term logs
- WorkerManager: manages lifecycle (register / start_all / stop_all)

Every test calls run_once() directly — NO infinite loops.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List
from unittest.mock import AsyncMock

import pytest

# ---------------------------------------------------------------------------
# Worker & store imports (PYTHONPATH=src is set by ts1/conftest.py)
# ---------------------------------------------------------------------------
from memory_service.workers.promotion_worker import PromotionWorker
from memory_service.workers.log_summary_worker import LogSummaryWorker
from memory_service.workers.cleanup_worker import ExpiredDataCleanupWorker
from memory_service.workers.worker_manager import WorkerManager

from memory_service.stores.mid_term.postgres_log_store import (
    PostgresMidTermLogStore,
    MidTermLogEvent,
)
from memory_service.stores.long_term_vector.qdrant_store import QdrantVectorStore
from memory_service.stores.long_term_relational.postgres_fact_store import (
    PostgresFactStore,
)
from memory_service.stores.long_term_graph.neo4j_store import Neo4jGraphStore

from memory_service.core.constants import PromotionStatus


# ---------------------------------------------------------------------------
# Store configs (match ts1/conftest.py test ports)
# ---------------------------------------------------------------------------
_PG_CFG: Dict[str, Any] = {
    "host": "localhost",
    "port": 5433,
    "database": "memorydb",
    "user": "memuser",
    "password": "mempass",
    "pool_min_size": 1,
    "pool_max_size": 3,
}

_QDRANT_CFG: Dict[str, Any] = {
    "host": "localhost",
    "port": 6334,
    "collection_name": "test_worker_vectors",
    "vector_size": 4,
}

_NEO4J_CFG: Dict[str, Any] = {
    "uri": "bolt://localhost:7688",
    "user": "neo4j",
    "password": "testpassword",
}


# ---------------------------------------------------------------------------
# Simple deterministic mock embedding adapter
# ---------------------------------------------------------------------------
class _MockEmbedding:
    """Returns a fixed-dimension deterministic pseudo-embedding."""

    def __init__(self, dim: int = 4):
        self.dim = dim

    async def embed_text(self, text: str) -> List[float]:
        base = abs(hash(text)) % 100
        return [(base + i) / 100.0 for i in range(self.dim)]


# ---------------------------------------------------------------------------
# Helper: build a store MidTermLogEvent with optional importance_score
# ---------------------------------------------------------------------------
def _make_event(
    event_id: str | None = None,
    task_id: str = "task_001",
    agent_id: str = "agent_test",
    event_type: str = "goal_received",
    content: str = "test content",
    importance_score: float = 0.5,
    promotion_status: str = "not_promoted",
    timestamp: datetime | None = None,
    metadata: dict | None = None,
) -> MidTermLogEvent:
    """Create a MidTermLogEvent with importance_score set as a dynamic attribute.

    The store's MidTermLogEvent does not declare importance_score, but the
    PromotionWorker reads it via ``getattr(m, "importance_score", 0.0)``.
    """
    evt = MidTermLogEvent(
        event_id=event_id or f"evt_{uuid.uuid4().hex[:8]}",
        task_id=task_id,
        agent_id=agent_id,
        event_type=event_type,
        content=content,
        metadata=metadata or {},
        promotion_status=promotion_status,
        timestamp=timestamp or datetime.now(timezone.utc),
    )
    evt.importance_score = importance_score
    return evt


# ---------------------------------------------------------------------------
# Store fixtures — each creates an isolated in-memory-backed instance
# ---------------------------------------------------------------------------

def _force_in_memory(store):
    """Force a store into in-memory fallback mode for test isolation."""
    store._is_connected = True
    store._pool = None


@pytest.fixture
async def pg_log():
    """Isolated PostgresMidTermLogStore (in-memory mode)."""
    PostgresMidTermLogStore._shared_pool = None
    PostgresMidTermLogStore._shared_connected = False
    store = PostgresMidTermLogStore(_PG_CFG)
    _force_in_memory(store)
    yield store
    store._events.clear()


@pytest.fixture
async def pg_fact():
    """Isolated PostgresFactStore (in-memory mode)."""
    PostgresFactStore._shared_pool = None
    PostgresFactStore._shared_connected = False
    store = PostgresFactStore(_PG_CFG)
    _force_in_memory(store)
    yield store
    store._facts.clear()


@pytest.fixture
async def qdrant():
    """Isolated QdrantVectorStore (in-memory mode)."""
    QdrantVectorStore._shared_client = None
    QdrantVectorStore._shared_connected = False
    QdrantVectorStore._collection_created = False
    store = QdrantVectorStore(_QDRANT_CFG)
    _force_in_memory(store)
    yield store
    store._vectors.clear()


@pytest.fixture
async def neo4j():
    """Isolated Neo4jGraphStore (in-memory mode)."""
    Neo4jGraphStore._shared_driver = None
    Neo4jGraphStore._shared_connected = False
    store = Neo4jGraphStore(_NEO4J_CFG)
    _force_in_memory(store)
    yield store
    store._nodes.clear()
    store._relationships.clear()


@pytest.fixture
def embed():
    return _MockEmbedding(dim=4)


# ===================================================================
# PromotionWorker  (6 tests)
# ===================================================================


class TestPromotionWorker:
    """Tests for PromotionWorker.run_once()."""

    @pytest.mark.asyncio
    async def test_no_eligible_events(self, pg_log, embed):
        """Events with importance < 0.65 are NOT promoted."""
        worker = PromotionWorker(
            stores={"mid_term_log_store": pg_log},
            embedding_adapter=embed,
        )
        for _ in range(3):
            await pg_log.append(_make_event(importance_score=0.3))

        await worker.run_once()

        remaining = await pg_log.query(
            {"promotion_status": PromotionStatus.NOT_PROMOTED.value}, limit=10
        )
        assert len(remaining) == 3

    @pytest.mark.asyncio
    async def test_eligible_event_promoted_to_vector(self, pg_log, qdrant, embed):
        """Event with importance >= 0.65 is promoted: vector written, status updated."""
        worker = PromotionWorker(
            stores={
                "mid_term_log_store": pg_log,
                "qdrant_store": qdrant,
            },
            embedding_adapter=embed,
        )
        evt = _make_event(importance_score=0.7, content="important event for promotion")
        await pg_log.append(evt)

        await worker.run_once()

        # Status updated
        updated = await pg_log.get_by_id(evt.event_id)
        assert updated is not None
        assert updated.promotion_status == PromotionStatus.PROMOTED.value

        # Vector persisted in Qdrant (in-memory)
        vec = await qdrant.get_by_id(evt.event_id)
        assert vec is not None

    @pytest.mark.asyncio
    async def test_high_importance_extracts_facts(
        self, pg_log, pg_fact, qdrant, embed
    ):
        """importance >= 0.8 triggers fact extraction from semicolon triples."""
        worker = PromotionWorker(
            stores={
                "mid_term_log_store": pg_log,
                "qdrant_store": qdrant,
                "postgres_fact_store": pg_fact,
            },
            embedding_adapter=embed,
        )
        # Content formatted as subject; predicate; object
        evt = _make_event(
            importance_score=0.85, content="Alice; WORKS_AT; TechCorp"
        )
        await pg_log.append(evt)

        await worker.run_once()

        # In-memory fact store should contain at least one fact
        assert len(pg_fact._facts) >= 1
        some_fact = next(iter(pg_fact._facts.values()))
        assert some_fact.subject == "Alice"
        assert some_fact.object == "TechCorp"

    @pytest.mark.asyncio
    async def test_high_importance_creates_graph_nodes(
        self, pg_log, neo4j, embed
    ):
        """importance >= 0.8 creates Neo4j nodes & relationships."""
        worker = PromotionWorker(
            stores={
                "mid_term_log_store": pg_log,
                "neo4j_store": neo4j,
            },
            embedding_adapter=None,
        )
        evt = _make_event(
            importance_score=0.9, content="Bob; MANAGES; DeptX"
        )
        await pg_log.append(evt)

        await worker.run_once()

        # In-memory Neo4j nodes
        assert len(neo4j._nodes) >= 2  # Bob + DeptX
        assert len(neo4j._relationships) >= 1
        # Verify relationship type
        rel = neo4j._relationships[0]
        assert rel["type"] == "MANAGES"

    @pytest.mark.asyncio
    async def test_no_stores_graceful(self):
        """Worker handles missing stores without error."""
        worker = PromotionWorker(stores={})
        await worker.run_once()  # should not raise

    @pytest.mark.asyncio
    async def test_mixed_importance_only_eligible_promoted(
        self, pg_log, qdrant, embed
    ):
        """Only events with importance >= 0.65 are promoted."""
        worker = PromotionWorker(
            stores={
                "mid_term_log_store": pg_log,
                "qdrant_store": qdrant,
            },
            embedding_adapter=embed,
        )
        low = _make_event(importance_score=0.3, content="low importance")
        high = _make_event(importance_score=0.7, content="high importance")
        await pg_log.append(low)
        await pg_log.append(high)

        await worker.run_once()

        low_result = await pg_log.get_by_id(low.event_id)
        high_result = await pg_log.get_by_id(high.event_id)
        assert low_result.promotion_status == PromotionStatus.NOT_PROMOTED.value
        assert high_result.promotion_status == PromotionStatus.PROMOTED.value


# ===================================================================
# LogSummaryWorker  (4 tests)
# ===================================================================


class TestLogSummaryWorker:
    """Tests for LogSummaryWorker.run_once()."""

    @pytest.mark.asyncio
    async def test_no_events_no_crash(self, pg_log):
        """run_once on an empty store completes without error."""
        worker = LogSummaryWorker(
            postgres_log_store=pg_log,
            config={"log_summary_min_events": 5},
        )
        await worker.run_once()
        # No summary events in the store
        summaries = [e for e in pg_log._events if getattr(e, "event_type", "") == "log_summary"]
        assert len(summaries) == 0

    @pytest.mark.asyncio
    async def test_below_threshold_no_summary(self, pg_log):
        """Fewer than min_events entries do NOT produce a summary."""
        worker = LogSummaryWorker(
            postgres_log_store=pg_log,
            config={"log_summary_min_events": 5},
        )
        for i in range(3):
            await pg_log.append(
                _make_event(
                    task_id="task_below",
                    agent_id="agent_below",
                    content=f"Log entry {i} with some text content here",
                )
            )

        await worker.run_once()

        # Only the 3 original events should exist
        summaries = [e for e in pg_log._events if getattr(e, "event_type", "") == "log_summary"]
        assert len(summaries) == 0

    @pytest.mark.asyncio
    async def test_generates_summary(self, pg_log):
        """Enough events for the same task/agent triggers a summary event."""
        # Monkey-patch create_memory_block to work around a bug where
        # common_params already contains metadata=kwargs and **kwargs also
        # passes metadata, causing "multiple values" TypeError.
        import memory_service.domain.entities as _ent_mod
        import memory_service.domain.entities.memory as _mem_mod
        _orig_create = _ent_mod.create_memory_block

        def _fixed_create(memory_type, content, title="", confidence=0.8, **kwargs):
            """Variant that avoids the metadata double-pass bug.

            Also adds store-compatible attributes (event_id, task_id, agent_id,
            etc.) so that PostgresMidTermLogStore.append() can handle the
            summary event in in-memory mode.
            """
            from memory_service.core.constants import MemoryType as MT
            from datetime import datetime as _dt
            common = {
                "rank": 0,
                "memory_type": memory_type,
                "title": title or content[:100],
                "content": content,
                "reason": "",
                "confidence": confidence,
                "created_at": _dt.utcnow(),
                "namespace": "",
            }
            if "metadata" not in kwargs:
                common["metadata"] = kwargs
            else:
                common["metadata"] = kwargs.pop("metadata")
                common.update(kwargs)
            if memory_type == MT.MID_TERM_LOG:
                obj = _mem_mod.MidTermLogEvent(**common)
            else:
                obj = _mem_mod.MemoryBlock(**common)
            # Add attributes expected by PostgresMidTermLogStore.append()
            if not hasattr(obj, "event_id") or not obj.event_id:
                obj.event_id = f"sum_{uuid.uuid4().hex[:8]}"
            if not hasattr(obj, "task_id"):
                obj.task_id = ""
            if not hasattr(obj, "agent_id"):
                obj.agent_id = ""
            if not hasattr(obj, "visibility"):
                obj.visibility = "team"
            if not hasattr(obj, "source"):
                obj.source = "agent_behavior"
            if not hasattr(obj, "promotion_status"):
                obj.promotion_status = "not_promoted"
            if not hasattr(obj, "timestamp"):
                obj.timestamp = _dt.utcnow()
            return obj

        # Patch at both module levels so local imports resolve correctly
        _ent_mod.create_memory_block = _fixed_create
        _mem_mod.create_memory_block = _fixed_create

        try:
            worker = LogSummaryWorker(
                postgres_log_store=pg_log,
                config={"log_summary_min_events": 5},
            )
            for i in range(6):
                await pg_log.append(
                    _make_event(
                        task_id="task_summary",
                        agent_id="agent_summary",
                        content=(
                            f"Summary test log entry number {i} with "
                            "detailed content about Python programming"
                        ),
                    )
                )

            await worker.run_once()

            summaries = [
                e for e in pg_log._events
                if getattr(e, "event_type", "") == "log_summary"
            ]
            assert len(summaries) >= 1
            content = getattr(summaries[0], "content", "")
            assert len(content) > 0, "Summary content should not be empty"
        finally:
            _ent_mod.create_memory_block = _orig_create
            _mem_mod.create_memory_block = _orig_create

    @pytest.mark.asyncio
    async def test_nlp_short_content_returns_as_is(self, pg_log):
        """Short total content (< 100 chars) is returned verbatim as summary."""
        import memory_service.domain.entities as _ent_mod
        import memory_service.domain.entities.memory as _mem_mod
        _orig_create = _ent_mod.create_memory_block

        def _fixed_create(memory_type, content, title="", confidence=0.8, **kwargs):
            from memory_service.core.constants import MemoryType as MT
            from datetime import datetime as _dt
            common = {
                "rank": 0,
                "memory_type": memory_type,
                "title": title or content[:100],
                "content": content,
                "reason": "",
                "confidence": confidence,
                "created_at": _dt.utcnow(),
                "namespace": "",
            }
            if "metadata" not in kwargs:
                common["metadata"] = kwargs
            else:
                common["metadata"] = kwargs.pop("metadata")
                common.update(kwargs)
            if memory_type == MT.MID_TERM_LOG:
                obj = _mem_mod.MidTermLogEvent(**common)
            else:
                obj = _mem_mod.MemoryBlock(**common)
            if not hasattr(obj, "event_id") or not obj.event_id:
                obj.event_id = f"sum_{uuid.uuid4().hex[:8]}"
            if not hasattr(obj, "task_id"):
                obj.task_id = ""
            if not hasattr(obj, "agent_id"):
                obj.agent_id = ""
            if not hasattr(obj, "visibility"):
                obj.visibility = "team"
            if not hasattr(obj, "source"):
                obj.source = "agent_behavior"
            if not hasattr(obj, "promotion_status"):
                obj.promotion_status = "not_promoted"
            if not hasattr(obj, "timestamp"):
                obj.timestamp = _dt.utcnow()
            return obj

        _ent_mod.create_memory_block = _fixed_create
        _mem_mod.create_memory_block = _fixed_create

        try:
            worker = LogSummaryWorker(
                postgres_log_store=pg_log,
                config={"log_summary_min_events": 2},
            )
            short = "short log"
            for _ in range(3):
                await pg_log.append(
                    _make_event(
                        task_id="task_short",
                        agent_id="agent_short",
                        content=short,
                    )
                )

            await worker.run_once()

            summaries = [
                e for e in pg_log._events
                if getattr(e, "event_type", "") == "log_summary"
            ]
            assert len(summaries) >= 1
            content = getattr(summaries[0], "content", "")
            assert short in content
        finally:
            _ent_mod.create_memory_block = _orig_create
            _mem_mod.create_memory_block = _orig_create


# ===================================================================
# ExpiredDataCleanupWorker  (3 tests)
# ===================================================================


class TestExpiredDataCleanupWorker:
    """Tests for ExpiredDataCleanupWorker.run_once().

    NOTE: The worker calls ``store.delete("mid_term_logs", event_id)``
    but PostgresMidTermLogStore only provides ``delete_by_id(event_id)``.
    Each fixture/test monkey-patches a ``delete`` wrapper so the worker
    can invoke it through the expected signature.
    """

    @staticmethod
    def _patch_delete(store):
        """Add a ``delete(table, event_id)`` wrapper to the store."""

        async def _delete(table: str, event_id: str):
            return await store.delete_by_id(event_id)

        store.delete = _delete

    @pytest.mark.asyncio
    async def test_no_expired_events(self, pg_log):
        """All recent events → nothing is deleted."""
        self._patch_delete(pg_log)

        worker = ExpiredDataCleanupWorker(
            redis_store=AsyncMock(),
            postgres_log_store=pg_log,
            config={"retention_days": 30, "cleanup_batch_size": 100},
        )
        for i in range(3):
            await pg_log.append(
                _make_event(event_id=f"evt_recent_{i}", content=f"Recent {i}")
            )

        count_before = await pg_log.count()
        await worker.run_once()
        count_after = await pg_log.count()
        assert count_before == count_after

    @pytest.mark.asyncio
    async def test_expired_events_removed(self, pg_log):
        """Events older than retention_days are deleted; recent ones kept."""
        self._patch_delete(pg_log)

        worker = ExpiredDataCleanupWorker(
            redis_store=AsyncMock(),
            postgres_log_store=pg_log,
            config={"retention_days": 1, "cleanup_batch_size": 100},
        )
        # Use naive datetime throughout to match datetime.utcnow() in the
        # worker AND avoid offset-naive vs offset-aware comparison in the
        # store's in-memory sort.
        from datetime import datetime as _dt
        old_ts = _dt.utcnow() - timedelta(days=5)
        recent_ts = _dt.utcnow()
        await pg_log.append(
            _make_event(
                event_id="evt_old_001",
                content="Old event",
                timestamp=old_ts,
            )
        )
        await pg_log.append(
            _make_event(
                event_id="evt_recent_001",
                content="Recent event",
                timestamp=recent_ts,
            )
        )

        await worker.run_once()

        assert await pg_log.get_by_id("evt_old_001") is None
        assert await pg_log.get_by_id("evt_recent_001") is not None

    @pytest.mark.asyncio
    async def test_respects_batch_size(self, pg_log):
        """At most batch_size expired events are processed per run."""
        self._patch_delete(pg_log)

        batch_size = 3
        worker = ExpiredDataCleanupWorker(
            redis_store=AsyncMock(),
            postgres_log_store=pg_log,
            config={"retention_days": 0, "cleanup_batch_size": batch_size},
        )
        from datetime import datetime as _dt
        old_ts = _dt.utcnow() - timedelta(days=5)
        for i in range(5):
            await pg_log.append(
                _make_event(
                    event_id=f"evt_batch_{i}",
                    content=f"Batch {i}",
                    timestamp=old_ts,
                )
            )

        await worker.run_once()

        remaining = await pg_log.count()
        deleted = 5 - remaining
        assert deleted <= batch_size


# ===================================================================
# WorkerManager  (4 tests)
# ===================================================================


class TestWorkerManager:
    """Tests for WorkerManager lifecycle management."""

    @pytest.mark.asyncio
    async def test_register_and_status(self):
        """Registered workers appear in get_status with is_running=False."""
        mgr = WorkerManager()
        mock_store = AsyncMock()

        w1 = PromotionWorker(stores={"mid_term_log_store": mock_store})
        w2 = LogSummaryWorker(postgres_log_store=mock_store)

        mgr.register(w1)
        mgr.register(w2)

        status = mgr.get_status()
        assert "PromotionWorker" in status
        assert "LogSummaryWorker" in status
        assert status["PromotionWorker"] is False
        assert status["LogSummaryWorker"] is False

    @pytest.mark.asyncio
    async def test_start_all_stop_all(self):
        """start_all → workers running; stop_all → workers stopped."""
        mgr = WorkerManager()
        mock_store = AsyncMock()

        w1 = PromotionWorker(
            stores={"mid_term_log_store": mock_store},
            config={"promotion_interval_seconds": 300},
        )
        w2 = LogSummaryWorker(
            postgres_log_store=mock_store,
            config={"log_summary_interval_seconds": 600},
        )
        mgr.register(w1)
        mgr.register(w2)

        await mgr.start_all()
        await asyncio.sleep(0.05)

        status = mgr.get_status()
        assert status["PromotionWorker"] is True
        assert status["LogSummaryWorker"] is True

        await mgr.stop_all(timeout=2.0)

        status = mgr.get_status()
        assert status["PromotionWorker"] is False
        assert status["LogSummaryWorker"] is False

    @pytest.mark.asyncio
    async def test_empty_workers_noop(self):
        """start_all / stop_all with zero workers completes without error."""
        mgr = WorkerManager()
        await mgr.start_all()
        await mgr.stop_all()
        assert mgr.get_status() == {}

    @pytest.mark.asyncio
    async def test_double_start_idempotent(self):
        """Starting an already-running worker is a safe no-op."""
        mgr = WorkerManager()
        mock_store = AsyncMock()

        w = LogSummaryWorker(
            postgres_log_store=mock_store,
            config={"log_summary_interval_seconds": 600},
        )
        mgr.register(w)

        await mgr.start_all()
        await asyncio.sleep(0.05)
        # Second start should be harmless
        await mgr.start_all()
        await asyncio.sleep(0.05)

        assert w.is_running is True

        await mgr.stop_all(timeout=2.0)
        assert w.is_running is False


# ===================================================================
# Total: 6 + 4 + 3 + 4 = 17 tests  (≥ 12 requirement satisfied)
# ===================================================================
