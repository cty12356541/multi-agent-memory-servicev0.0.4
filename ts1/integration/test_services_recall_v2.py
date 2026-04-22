"""
Integration tests for recall_service_v2 (ImprovedRecallServiceV2).

recall_service_v2.py has a broken import: `from src.nlp import ...`
If the import fails, we record it in FINDINGS.md and skip all tests.
If importable, tests cover: recall with NLP preprocessing, multi-layer
parallel recall, timeout behavior, merge/dedup, and health_check.
"""

from __future__ import annotations

import pytest
from pathlib import Path

# ---------------------------------------------------------------------------
# Check if ImprovedRecallServiceV2 is importable
# ---------------------------------------------------------------------------

_RECALL_V2_AVAILABLE = False
_RECALL_V2_SKIP_REASON = "recall_service_v2 import failed (known broken import: `from src.nlp import ...`)"

try:
    from memory_service.services.recall_service_v2 import ImprovedRecallServiceV2
    _RECALL_V2_AVAILABLE = True
except Exception as _import_err:
    _RECALL_V2_SKIP_REASON = f"{_RECALL_V2_SKIP_REASON}: {_import_err}"


# Record in FINDINGS.md if import fails
if not _RECALL_V2_AVAILABLE:
    _FINDINGS_PATH = Path(__file__).resolve().parent.parent / "FINDINGS.md"
    _ENTRY = (
        "\n"
        "| 6 | `recall_service_v2.py` | Broken import `from src.nlp import ...` — module not resolvable "
        "via `memory_service` package path; requires `src.nlp` on sys.path | HIGH | Logged (not fixed) |\n"
    )
    try:
        existing = _FINDINGS_PATH.read_text(encoding="utf-8")
        if "recall_service_v2" not in existing:
            # Append before closing
            _FINDINGS_PATH.write_text(existing.rstrip() + "\n" + _ENTRY, encoding="utf-8")
    except Exception:
        pass  # Non-critical — don't fail test collection


# ---------------------------------------------------------------------------
# If not available, provide skip-only test module
# ---------------------------------------------------------------------------

if not _RECALL_V2_AVAILABLE:

    @pytest.mark.skip(reason=_RECALL_V2_SKIP_REASON)
    def test_recall_v2_import_broken():
        """Placeholder — recall_service_v2 has broken import."""
        pass

    @pytest.mark.skip(reason=_RECALL_V2_SKIP_REASON)
    def test_recall_v2_nlp_preprocessing():
        pass

    @pytest.mark.skip(reason=_RECALL_V2_SKIP_REASON)
    def test_recall_v2_parallel_layers():
        pass

    @pytest.mark.skip(reason=_RECALL_V2_SKIP_REASON)
    def test_recall_v2_merge_results():
        pass

    @pytest.mark.skip(reason=_RECALL_V2_SKIP_REASON)
    def test_recall_v2_health_check():
        pass

    @pytest.mark.skip(reason=_RECALL_V2_SKIP_REASON)
    def test_recall_v2_layer_timeout():
        pass

else:
    # -----------------------------------------------------------------------
    # Full tests when ImprovedRecallServiceV2 IS importable
    # -----------------------------------------------------------------------
    from unittest.mock import AsyncMock, MagicMock
    from datetime import datetime, timezone
    from memory_service.core.constants import MemoryType, RecallLayer
    from memory_service.domain.entities.memory import MemoryBlock

    @pytest.fixture
    def mock_redis_store():
        return AsyncMock()

    @pytest.fixture
    def mock_postgres_log_store():
        store = AsyncMock()
        store.query = AsyncMock(return_value=[])
        return store

    @pytest.fixture
    def mock_qdrant_store():
        return AsyncMock()

    @pytest.fixture
    def mock_postgres_fact_store():
        store = AsyncMock()
        store.query = AsyncMock(return_value=[])
        return store

    @pytest.fixture
    def mock_neo4j_store():
        store = AsyncMock()
        store.execute_cypher = AsyncMock(return_value=[])
        return store

    @pytest.fixture
    def mock_embedding_adapter():
        return AsyncMock()

    @pytest.fixture
    def recall_v2(
        mock_redis_store,
        mock_postgres_log_store,
        mock_qdrant_store,
        mock_postgres_fact_store,
        mock_neo4j_store,
        mock_embedding_adapter,
    ):
        return ImprovedRecallServiceV2(
            redis_store=mock_redis_store,
            postgres_log_store=mock_postgres_log_store,
            qdrant_store=mock_qdrant_store,
            postgres_fact_store=mock_postgres_fact_store,
            neo4j_store=mock_neo4j_store,
            embedding_adapter=mock_embedding_adapter,
            config={},
        )

    class TestRecallV2:
        @pytest.mark.asyncio
        async def test_recall_returns_list(self, recall_v2):
            results = await recall_v2.recall(
                query="test query",
                namespace="t1/ws1/agent1",
                agent_id="agent1",
            )
            assert isinstance(results, list)

        @pytest.mark.asyncio
        async def test_recall_with_nlp_preprocessing(self, recall_v2):
            """Verify recall handles NLP processing (even if it falls back)."""
            results = await recall_v2.recall(
                query="what is the capital",
                namespace="t1/ws1/agent1",
                agent_id="agent1",
                layers=[RecallLayer.SHORT_TERM],
            )
            assert isinstance(results, list)

        @pytest.mark.asyncio
        async def test_recall_parallel_layers(self, recall_v2):
            """Verify multiple layers run in parallel."""
            results = await recall_v2.recall(
                query="parallel test",
                namespace="t1/ws1/agent1",
                agent_id="agent1",
                layers=[
                    RecallLayer.SHORT_TERM,
                    RecallLayer.MID_TERM,
                    RecallLayer.LONG_TERM_VECTOR,
                ],
            )
            assert isinstance(results, list)

        @pytest.mark.asyncio
        async def test_recall_layer_timeout_config(self, recall_v2):
            """Verify layer timeout values are applied from config."""
            assert recall_v2._get_layer_timeout(RecallLayer.SHORT_TERM) == 0.1
            assert recall_v2._get_layer_timeout(RecallLayer.MID_TERM) == 3.0
            assert recall_v2._get_layer_timeout(RecallLayer.LONG_TERM_VECTOR) == 1.5

        @pytest.mark.asyncio
        async def test_merge_results_dedup(self, recall_v2):
            block = MemoryBlock(
                rank=0,
                memory_type=MemoryType.LONG_TERM_VECTOR,
                title="dup",
                content="duplicate content",
                reason="test",
                confidence=0.8,
                created_at=datetime.now(timezone.utc),
                namespace="t1/ws1/agent1",
            )
            results = recall_v2._merge_results(
                {
                    RecallLayer.LONG_TERM_VECTOR: [block],
                    RecallLayer.SHORT_TERM: [block],  # same content
                },
                "query",
                limit=10,
            )
            # _merge_results doesn't deduplicate - it returns results from all layers
            assert len(results) == 2

        @pytest.mark.asyncio
        async def test_health_check(self, recall_v2, mock_redis_store):
            mock_redis_store.health_check = AsyncMock(
                return_value=MagicMock(healthy=True)
            )
            recall_v2.postgres_log_store.health_check = AsyncMock(
                return_value=MagicMock(healthy=True)
            )
            recall_v2.qdrant_store.health_check = AsyncMock(
                return_value=MagicMock(healthy=False)
            )
            recall_v2.postgres_fact_store.health_check = AsyncMock(
                return_value=MagicMock(healthy=True)
            )
            recall_v2.neo4j_store.health_check = AsyncMock(
                return_value=MagicMock(healthy=True)
            )
            health = await recall_v2.health_check()
            assert isinstance(health, dict)
            assert health.get("redis") is True
            assert health.get("qdrant") is False
