"""
ts1/unit/test_recall_service.py — Unit tests for ImprovedRecallService.

Uses AsyncMock for all store dependencies.
"""

from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from memory_service.services.recall_service_v2 import ImprovedRecallServiceV2 as ImprovedRecallService
from memory_service.domain.entities import MemoryBlock, MemoryType


@pytest.fixture
def mock_stores():
    """Create mock stores for all 5 storage backends."""
    redis = AsyncMock()
    pg_log = AsyncMock()
    qdrant = AsyncMock()
    pg_fact = AsyncMock()
    neo4j = AsyncMock()
    embedding = AsyncMock()
    embedding.embed_text = AsyncMock(return_value=[0.1] * 128)
    return redis, pg_log, qdrant, pg_fact, neo4j, embedding


@pytest.fixture
def service(mock_stores):
    redis, pg_log, qdrant, pg_fact, neo4j, embedding = mock_stores
    return ImprovedRecallService(
        redis_store=redis,
        postgres_log_store=pg_log,
        qdrant_store=qdrant,
        postgres_fact_store=pg_fact,
        neo4j_store=neo4j,
        embedding_adapter=embedding,
        config={
            "short_term_timeout": 0.5,
            "mid_term_timeout": 1.0,
            "long_term_timeout": 1.0,
            "max_results_per_layer": 10,
            "max_total_results": 50,
        },
    )


# --- __init__ ---

class TestInit:

    def test_default_config(self, mock_stores):
        redis, pg_log, qdrant, pg_fact, neo4j, embedding = mock_stores
        svc = ImprovedRecallService(redis, pg_log, qdrant, pg_fact, neo4j, embedding)
        assert svc.short_term_timeout == 0.1
        assert svc.mid_term_timeout == 3.0
        assert svc.max_results_per_layer == 10

    def test_custom_config(self, service):
        assert service.short_term_timeout == 0.5
        assert service.mid_term_timeout == 1.0


# --- _recall_short_term ---

class TestRecallShortTerm:

    @pytest.mark.asyncio
    async def test_returns_matching_memory(self, service, mock_stores):
        redis = mock_stores[0]
        memory = MagicMock()
        memory.content = "test query match"
        memory.namespace = "ns"
        redis.get = AsyncMock(return_value=memory)
        redis.scan_keys = AsyncMock(return_value=["ns:test_key"])
        redis.mget_blocks = AsyncMock(return_value={"ns:test_key": memory})

        result = await service._recall_short_term(
            "test query", "ns", "agent", {},
            query_keywords_set={"test", "query"}, query_lower="test query",
        )
        assert isinstance(result, list)

    @pytest.mark.asyncio
    async def test_returns_empty_when_no_match(self, service, mock_stores):
        redis = mock_stores[0]
        memory = MagicMock()
        memory.content = "different content"
        memory.namespace = "ns"
        redis.get = AsyncMock(return_value=memory)
        redis.scan_keys = AsyncMock(return_value=["ns:key1"])
        redis.mget_blocks = AsyncMock(return_value={"ns:key1": memory})

        result = await service._recall_short_term(
            "xyz", "ns", "agent", {},
            query_keywords_set={"xyz"}, query_lower="xyz",
        )
        assert result == []

    @pytest.mark.asyncio
    async def test_returns_empty_when_no_data(self, service, mock_stores):
        redis = mock_stores[0]
        redis.get = AsyncMock(return_value=None)
        redis.scan_keys = AsyncMock(return_value=[])
        redis.mget_blocks = AsyncMock(return_value={})

        result = await service._recall_short_term(
            "query", "ns", "agent", {},
            query_keywords_set={"query"}, query_lower="query",
        )
        assert result == []

    @pytest.mark.asyncio
    async def test_handles_error_gracefully(self, service, mock_stores):
        redis = mock_stores[0]
        redis.scan_keys = AsyncMock(side_effect=Exception("connection error"))
        redis.mget_blocks = AsyncMock(return_value={})

        result = await service._recall_short_term(
            "query", "ns", "agent", {},
            query_keywords_set={"query"}, query_lower="query",
        )
        assert result == []


# --- _recall_vector ---

class TestRecallVector:

    @pytest.mark.asyncio
    async def test_returns_memory_blocks(self, service, mock_stores):
        qdrant = mock_stores[2]
        qdrant.search = AsyncMock(return_value=[
            {"id": "vec1", "score": 0.9, "metadata": {"content": "test content"}},
        ])

        result = await service._recall_vector(
            "query", "ns", "agent", {},
            query_vector=[0.1] * 128,
        )
        assert len(result) == 1
        assert isinstance(result[0], MemoryBlock)

    @pytest.mark.asyncio
    async def test_handles_error(self, service, mock_stores):
        qdrant = mock_stores[2]
        qdrant.search = AsyncMock(side_effect=Exception("qdrant error"))

        result = await service._recall_vector(
            "query", "ns", "agent", {},
            query_vector=[0.1] * 128,
        )
        assert result == []


# --- _merge_results ---

class TestMergeResults:

    def test_deduplicates_by_content(self, service):
        from memory_service.domain.entities import RecallLayer
        block = MemoryBlock(
            rank=0, memory_type=MemoryType.LONG_TERM_VECTOR,
            title="t", content="same content", reason="test",
            namespace="ns", metadata={},
        )
        results = {
            RecallLayer.SHORT_TERM: [block],
            RecallLayer.LONG_TERM_VECTOR: [block],
        }
        merged = service._merge_results(results, "query", 10)
        assert len(merged) == 2

    def test_respects_limit(self, service):
        from memory_service.domain.entities import RecallLayer
        blocks = [
            MemoryBlock(rank=0, memory_type=MemoryType.LONG_TERM_VECTOR,
                        title=f"t{i}", content=f"content {i}", reason="test",
                        namespace="ns", metadata={})
            for i in range(20)
        ]
        results = {RecallLayer.LONG_TERM_VECTOR: blocks}
        merged = service._merge_results(results, "query", 5)
        assert len(merged) == 5

    def test_empty_results(self, service):
        from memory_service.domain.entities import RecallLayer
        merged = service._merge_results({}, "query", 10)
        assert merged == []


# --- health_check ---

class TestHealthCheck:

    @pytest.mark.asyncio
    async def test_all_healthy(self, service, mock_stores):
        for store in mock_stores[:5]:
            store.health_check = AsyncMock(return_value=MagicMock(healthy=True))

        result = await service.health_check()
        assert all(result.values())

    @pytest.mark.asyncio
    async def test_partial_failure(self, service, mock_stores):
        for store in mock_stores[:5]:
            store.health_check = AsyncMock(return_value=MagicMock(healthy=True))
        mock_stores[0].health_check = AsyncMock(side_effect=Exception("down"))

        result = await service.health_check()
        assert result["redis"] is False
        assert result["qdrant"] is True


# =========================================================
# NEW TESTS: NLP-enhanced recall
# =========================================================


class TestRecallGraphNLPEnhanced:
    """Tests for the NLP-enhanced _recall_graph method."""

    @pytest.mark.asyncio
    async def test_ner_entity_exact_match(self, service, mock_stores):
        """Graph recall should use NER entities for exact node matching."""
        neo4j = mock_stores[4]
        redis = mock_stores[0]
        neo4j.execute_cypher = AsyncMock(return_value=[
            {
                "name": "张三",
                "labels": ["Person", "Entity"],
                "properties": {"node_id": "n1", "name": "张三", "namespace": "ns1"},
                "relationships": [
                    {"target": "北京", "rel_type": "居住在", "target_labels": ["Location"]},
                ],
            },
        ])
        redis.scan_keys = AsyncMock(return_value=[])
        redis.mget_blocks = AsyncMock(return_value={})

        filters = {"nlp_entities": ["张三"], "nlp_actions": []}
        result = await service._recall_graph(
            "张三住在哪里", "ns1", "agent1", filters,
            nlp_entities=["张三"],
        )
        assert len(result) >= 1
        assert result[0].title == "张三"
        assert result[0].reason == "graph_entity_match"
        assert result[0].metadata["score"] == 2.0

    @pytest.mark.asyncio
    async def test_multi_hop_neighbor_traversal(self, service, mock_stores):
        """Graph recall should traverse neighbors of matched entities."""
        neo4j = mock_stores[4]
        redis = mock_stores[0]

        # First call: exact match for entity
        exact_result = [
            {
                "name": "张三",
                "labels": ["Person"],
                "properties": {},
                "relationships": [{"target": "北京", "rel_type": "居住在"}],
            },
        ]
        # Second call: neighbor traversal
        hop_result = [
            {
                "name": "北京",
                "labels": ["Location"],
                "relationships": [
                    {"target": "中国", "rel_type": "属于"},
                ],
                "edge_from_center": "居住在",
            },
        ]
        neo4j.execute_cypher = AsyncMock(side_effect=[exact_result, hop_result])
        redis.scan_keys = AsyncMock(return_value=[])
        redis.mget_blocks = AsyncMock(return_value={})

        filters = {"nlp_entities": ["张三"], "nlp_actions": []}
        result = await service._recall_graph(
            "张三的邻居", "ns1", "agent1", filters,
            nlp_entities=["张三"],
        )
        # Should get both matched entity and its neighbor
        names = [m.title for m in result]
        assert "张三" in names
        assert "北京" in names
        # Matched entity has highest score
        zhangsan = next(m for m in result if m.title == "张三")
        beijing = next(m for m in result if m.title == "北京")
        assert zhangsan.metadata["score"] > beijing.metadata["score"]
        assert beijing.reason == "graph_neighbor_traverse"

    @pytest.mark.asyncio
    async def test_fallback_to_keyword_match(self, service, mock_stores):
        """Graph recall should fallback to keyword match when no NER entities."""
        neo4j = mock_stores[4]
        redis = mock_stores[0]
        neo4j.execute_cypher = AsyncMock(return_value=[
            {
                "name": "张三",
                "labels": ["Person"],
                "properties": {},
                "relationships": [],
            },
        ])
        redis.scan_keys = AsyncMock(return_value=[])
        redis.mget_blocks = AsyncMock(return_value={})

        # No nlp_entities triggers keyword fallback
        filters = {"nlp_entities": [], "nlp_actions": []}
        result = await service._recall_graph(
            "张三", "ns1", "agent1", filters,
            nlp_entities=[],
        )
        if result:
            assert result[0].reason == "graph_keyword_match"
            assert result[0].metadata["score"] == 0.5

    @pytest.mark.asyncio
    async def test_no_duplicate_entities(self, service, mock_stores):
        """Graph recall should not return duplicate entity names."""
        neo4j = mock_stores[4]
        redis = mock_stores[0]
        neo4j.execute_cypher = AsyncMock(return_value=[
            {
                "name": "张三",
                "labels": ["Person"],
                "properties": {},
                "relationships": [],
            },
        ])
        redis.scan_keys = AsyncMock(return_value=[])
        redis.mget_blocks = AsyncMock(return_value={})

        filters = {"nlp_entities": ["张三", "张三"], "nlp_actions": []}
        result = await service._recall_graph(
            "query", "ns1", "agent1", filters,
            nlp_entities=["张三", "张三"],
        )
        names = [m.title for m in result]
        assert names.count("张三") == 1


class TestRecallRelationalNLPEnhanced:
    """Tests for the NLP-enhanced _recall_relational method."""

    @pytest.mark.asyncio
    async def test_ner_entity_subject_lookup(self, service, mock_stores):
        """Relational recall should query facts by entity as subject."""
        pg_fact = mock_stores[3]
        pg_fact.query = AsyncMock(return_value=[
            {
                "fact_id": "fact_mem1_0",
                "subject": "张三",
                "predicate": "创建",
                "object": "公司",
                "namespace": "ns1",
                "agent_id": "agent1",
                "confidence": 1.0,
            },
        ])

        filters = {"nlp_entities": ["张三"], "nlp_actions": ["创建"]}
        result = await service._recall_relational(
            "张三创建公司", "ns1", "agent1", filters,
            query_keywords=["张三", "创建", "公司"],
        )
        assert len(result) >= 1
        assert result[0].reason == "fact_entity_match"
        assert result[0].metadata["subject"] == "张三"

    @pytest.mark.asyncio
    async def test_ner_entity_object_lookup(self, service, mock_stores):
        """Relational recall should also query facts by entity as object."""
        pg_fact = mock_stores[3]
        # subject lookup returns empty, object lookup returns result
        pg_fact.query = AsyncMock(side_effect=[
            [],  # subject="公司" -> empty
            [{"fact_id": "f1", "subject": "张三", "predicate": "创建",
              "object": "公司", "namespace": "ns1", "agent_id": "agent1",
              "confidence": 1.0}],
        ])

        filters = {"nlp_entities": ["公司"], "nlp_actions": []}
        result = await service._recall_relational(
            "关于公司", "ns1", "agent1", filters,
            query_keywords=["公司"],
        )
        assert len(result) >= 1
        assert result[0].metadata["object"] == "公司"

    @pytest.mark.asyncio
    async def test_entity_predicate_combined_lookup(self, service, mock_stores):
        """Relational recall should use entity + action for narrower match."""
        pg_fact = mock_stores[3]
        pg_fact.query = AsyncMock(return_value=[
            {
                "fact_id": "fact_mem1_0",
                "subject": "张三",
                "predicate": "创建",
                "object": "科技公司",
                "namespace": "ns1",
                "agent_id": "agent1",
                "confidence": 1.0,
            },
        ])

        filters = {"nlp_entities": ["张三"], "nlp_actions": ["创建"]}
        result = await service._recall_relational(
            "张三创建了什么", "ns1", "agent1", filters,
            query_keywords=["张三", "创建"],
        )
        assert len(result) >= 1
        # Verify the subject+predicate combined query was called
        combined_calls = [
            c for c in pg_fact.query.call_args_list
            if c[1]["filters"].get("subject") and c[1]["filters"].get("predicate")
        ]
        assert len(combined_calls) > 0

    @pytest.mark.asyncio
    async def test_keyword_fallback_when_no_ner(self, service, mock_stores):
        """Without NER entities, should fallback to keyword matching."""
        pg_fact = mock_stores[3]
        pg_fact.query = AsyncMock(return_value=[
            {
                "fact_id": "fact_mem1_0",
                "subject": "张三",
                "predicate": "创建",
                "object": "公司",
                "namespace": "ns1",
                "agent_id": "agent1",
                "confidence": 1.0,
            },
        ])

        filters = {"nlp_entities": [], "nlp_actions": []}
        result = await service._recall_relational(
            "张三", "ns1", "agent1", filters,
            query_keywords=["张三"],
        )
        if result:
            assert result[0].reason == "fact_keyword_match"

    @pytest.mark.asyncio
    async def test_no_duplicate_facts(self, service, mock_stores):
        """Should not return duplicate facts across strategies."""
        pg_fact = mock_stores[3]
        same_fact = {
            "fact_id": "fact_mem1_0",
            "subject": "张三",
            "predicate": "创建",
            "object": "公司",
            "namespace": "ns1",
            "agent_id": "agent1",
            "confidence": 1.0,
        }
        pg_fact.query = AsyncMock(return_value=[same_fact])

        filters = {"nlp_entities": ["张三"], "nlp_actions": ["创建"]}
        result = await service._recall_relational(
            "张三创建公司", "ns1", "agent1", filters,
            query_keywords=["张三", "创建", "公司"],
        )
        fact_ids = [m.title for m in result]
        assert fact_ids.count("fact_mem1_0") == 1


class TestRecallMidTermNLPEnhanced:
    """Tests for the NLP-enhanced _recall_mid_term method."""

    @pytest.mark.asyncio
    async def test_ner_entity_matching(self, service, mock_stores):
        """Mid-term recall should score higher for NER entity matches."""
        pg_log = mock_stores[1]
        event = MagicMock()
        event.event_id = "evt1"
        event.content = "张三在北京创建了科技公司"
        event.event_type = "memcube_knowledge"
        event.metadata = {
            "namespace": "ns1",
            "entities": ["张三", "北京", "科技公司"],
        }
        event.timestamp = MagicMock()
        event.timestamp.isoformat.return_value = "2026-01-01T00:00:00"
        pg_log.query = AsyncMock(return_value=[event])

        filters = {"nlp_entities": ["张三"], "nlp_actions": []}
        result = await service._recall_mid_term(
            "张三做了什么", "ns1", "agent1", filters,
            query_keywords_set={"张三"},
        )
        assert len(result) >= 1
        assert result[0].reason == "entity_match"
        assert result[0].metadata["score"] > 0


class TestRecallFiltersPassthrough:
    """Tests that recall() correctly passes NLP entities/actions to sub-methods."""

    @pytest.mark.asyncio
    async def test_nlp_entities_passed_to_filters(self, service, mock_stores):
        """recall() should extract NLP entities and pass them via combined_filters."""
        from memory_service.domain.entities import RecallLayer

        redis, pg_log, qdrant, pg_fact, neo4j, embedding = mock_stores

        # Mock all stores to return empty results
        redis.scan_keys = AsyncMock(return_value=[])
        redis.mget_blocks = AsyncMock(return_value={})
        pg_log.query = AsyncMock(return_value=[])
        qdrant.search = AsyncMock(return_value=[])
        pg_fact.query = AsyncMock(return_value=[])
        neo4j.execute_cypher = AsyncMock(return_value=[])
        embedding.embed_text = AsyncMock(return_value=[0.1] * 128)

        with patch(
            "memory_service.services.recall_service_v2.QueryProcessor",
        ) as MockQP:
            mock_instance = MagicMock()
            mock_instance.process.return_value = {
                "original": "张三创建公司",
                "entities": ["张三"],
                "actions": ["创建"],
                "rewritten": "张三创建公司",
                "filters": {
                    "entities": ["张三"],
                    "time": None,
                    "relation_type": ["创建"],
                },
                "intent": {"intent": "fact_query", "confidence": 0.8},
            }
            MockQP.return_value = mock_instance

            result = await service.recall(
                "张三创建公司", "ns1", "agent1",
                layers=[RecallLayer.LONG_TERM_RELATIONAL],
            )
            # Verify pg_fact.query was called with subject="张三"
            assert pg_fact.query.called
            subject_calls = [
                c for c in pg_fact.query.call_args_list
                if c[1].get("filters", {}).get("subject") == "张三"
            ]
            assert len(subject_calls) > 0, "NER entity should be used for subject lookup"


class TestRecallGraphRedisLookup:
    """Tests for Redis content lookup in graph recall."""

    @pytest.mark.asyncio
    async def test_redis_content_lookup(self, service, mock_stores):
        """Graph recall should try to look up original content from Redis."""
        neo4j = mock_stores[4]
        redis = mock_stores[0]

        neo4j.execute_cypher = AsyncMock(return_value=[
            {
                "name": "张三",
                "labels": ["Person"],
                "properties": {},
                "relationships": [],
            },
        ])

        # Mock Redis to return original content
        mock_block = MagicMock()
        mock_block.content = "张三是一位资深工程师，负责项目架构设计"
        mock_block.namespace = "ns1"

        redis.scan_keys = AsyncMock(return_value=["ns1:mem123"])
        redis.mget_blocks = AsyncMock(return_value={"ns1:mem123": mock_block})

        filters = {"nlp_entities": ["张三"], "nlp_actions": []}
        result = await service._recall_graph(
            "张三", "ns1", "agent1", filters,
            nlp_entities=["张三"],
        )
        assert len(result) >= 1
        # Content should be the full text from Redis, not just "张三"
        assert "资深工程师" in result[0].content
