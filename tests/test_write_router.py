"""WriteRouter unit tests — all stores are AsyncMock, no real backends."""

import pytest
from unittest.mock import AsyncMock, patch

from memory_service.services.write_router import WriteRouter
from nlp.memcube import MemCubeSchema, MemCubeContent


@pytest.fixture
def memcube():
    return MemCubeSchema(
        mem_id="dx_test",
        type="knowledge",
        content=MemCubeContent(
            original_text="test text",
            entities=["Entity1"],
            entity_types={"Entity1": "PER"},
            relations=["Entity1->knows->Entity2"],
            keywords=["test"],
        ),
    )


@pytest.fixture
def metadata():
    return {"namespace": "ns1", "agent_id": "agent1"}


# ------------------------------------------------------------------
# Test 1: All stores succeed
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_route_write_all_stores_success(memcube, metadata):
    redis = AsyncMock()
    redis.set = AsyncMock(return_value=True)
    redis.build_inverted_index_for_memory = AsyncMock(return_value=2)
    log = AsyncMock()
    log.append = AsyncMock(return_value=True)
    fact = AsyncMock()
    fact.insert = AsyncMock(return_value="fact_123")
    qdrant = AsyncMock()
    neo4j = AsyncMock()
    neo4j.create_node = AsyncMock(return_value="node_1")
    neo4j.create_relationship = AsyncMock(return_value=True)

    router = WriteRouter(
        stores={
            "redis_store": redis,
            "mid_term_log_store": log,
            "postgres_fact_store": fact,
            "qdrant_store": qdrant,
            "neo4j_store": neo4j,
        }
    )
    result = await router.route_write("test text", memcube, metadata)
    assert result["success"] is True
    assert len(result["decision"]["target_stores"]) >= 3
    log.append.assert_called_once()


# ------------------------------------------------------------------
# Test 2: Redis failure graceful
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_route_write_redis_failure_graceful(memcube, metadata):
    redis = AsyncMock()
    redis.set = AsyncMock(side_effect=RuntimeError("Redis down"))
    log = AsyncMock()
    log.append = AsyncMock(return_value=True)

    router = WriteRouter(
        stores={
            "redis_store": redis,
            "mid_term_log_store": log,
            "postgres_fact_store": None,
            "qdrant_store": None,
            "neo4j_store": None,
        }
    )
    result = await router.route_write("test", memcube, metadata)
    assert result["success"] is True
    assert "mid_term_log_store" in result["decision"]["target_stores"]


# ------------------------------------------------------------------
# Test 3: PG-Log failure graceful
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_route_write_pg_log_failure_graceful(memcube, metadata):
    log = AsyncMock()
    log.append = AsyncMock(side_effect=RuntimeError("PG down"))

    router = WriteRouter(
        stores={
            "redis_store": None,
            "mid_term_log_store": log,
            "postgres_fact_store": None,
            "qdrant_store": None,
            "neo4j_store": None,
        }
    )
    result = await router.route_write("test", memcube, metadata)
    assert result["success"] is True


# ------------------------------------------------------------------
# Test 4: No relations = no facts/neo4j calls
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_route_write_no_relations_no_facts(metadata):
    mc = MemCubeSchema(
        mem_id="dx_nr",
        content=MemCubeContent(original_text="no relations"),
    )
    fact = AsyncMock()
    neo4j = AsyncMock()
    log = AsyncMock()
    log.append = AsyncMock(return_value=True)

    router = WriteRouter(
        stores={
            "redis_store": None,
            "mid_term_log_store": log,
            "postgres_fact_store": fact,
            "qdrant_store": None,
            "neo4j_store": neo4j,
        }
    )
    result = await router.route_write("test", mc, metadata)
    fact.insert.assert_not_called()
    neo4j.create_node.assert_not_called()


# ------------------------------------------------------------------
# Test 5: Embedding is async (create_task used)
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_route_write_embedding_is_async(memcube, metadata):
    qdrant = AsyncMock()
    log = AsyncMock()
    log.append = AsyncMock(return_value=True)

    router = WriteRouter(
        stores={
            "redis_store": None,
            "mid_term_log_store": log,
            "postgres_fact_store": None,
            "qdrant_store": qdrant,
            "neo4j_store": None,
        }
    )
    with patch("memory_service.services.write_router.asyncio.create_task") as mock_ct:
        result = await router.route_write("test", memcube, metadata)
        mock_ct.assert_called_once()


# ------------------------------------------------------------------
# Test 6: Returns correct structure
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_route_write_returns_correct_structure(memcube, metadata):
    router = WriteRouter(
        stores={
            "redis_store": None,
            "mid_term_log_store": None,
            "postgres_fact_store": None,
            "qdrant_store": None,
            "neo4j_store": None,
        }
    )
    result = await router.route_write("test", memcube, metadata)
    assert "success" in result
    assert "decision" in result
    assert "target_stores" in result["decision"]
    assert "mem_id" in result
    assert result["mem_id"] == "dx_test"
