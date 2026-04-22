"""Store write unit tests — all stores in memory-fallback mode, no real backends."""

import pytest

from memory_service.stores.short_term.redis_store import RedisShortTermStore
from memory_service.stores.mid_term.postgres_log_store import (
    PostgresMidTermLogStore,
    MidTermLogEvent,
)
from memory_service.stores.long_term_relational.postgres_fact_store import PostgresFactStore
from memory_service.stores.long_term_vector.qdrant_store import QdrantVectorStore
from memory_service.stores.long_term_graph.neo4j_store import Neo4jGraphStore
from memory_service.domain.entities import MemoryBlock
from memory_service.core.constants import MemoryType


@pytest.fixture(autouse=True)
def _reset_shared_connections():
    """Reset class-level shared connections before each test to avoid stale state."""
    RedisShortTermStore._shared_client = None
    RedisShortTermStore._shared_connected = False
    PostgresMidTermLogStore._shared_pool = None
    PostgresMidTermLogStore._shared_connected = False
    PostgresFactStore._shared_pool = None
    PostgresFactStore._shared_connected = False
    QdrantVectorStore._shared_client = None
    QdrantVectorStore._shared_connected = False
    Neo4jGraphStore._shared_driver = None
    Neo4jGraphStore._shared_connected = False
    yield


# ------------------------------------------------------------------
# 1–2: Redis inverted index
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_redis_inverted_index_add_and_search():
    s = RedisShortTermStore({"host": "localhost", "port": 6379})
    await s.add_to_inverted_index("ns1", "kw1", "m1", 0.9)
    r = await s.search_inverted_index("ns1", "kw1", 5)
    assert len(r) == 1
    assert r[0][0] == "m1"
    assert r[0][1] == 0.9


@pytest.mark.asyncio
async def test_redis_inverted_index_batch():
    s = RedisShortTermStore({"host": "localhost", "port": 6379})
    c = await s.build_inverted_index_for_memory("ns1", "m2", ["a", "b", "c"])
    assert c == 3


# ------------------------------------------------------------------
# 3: Redis cache write
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_redis_cache_write():
    s = RedisShortTermStore({"host": "localhost", "port": 6379})
    block = MemoryBlock(
        rank=0,
        memory_type=MemoryType.SHORT_TERM,
        title="t",
        content="c",
        reason="test",
        source_refs=[],
        confidence=1.0,
        namespace="ns1",
    )
    ok = await s.set("test_key", block)
    assert ok is True
    got = await s.get("test_key")
    assert got is not None


# ------------------------------------------------------------------
# 4: PG-Log append (memory fallback)
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_pg_log_append():
    s = PostgresMidTermLogStore({"host": "localhost", "port": 5432, "database": "test"})
    evt = MidTermLogEvent(
        event_id="evt_test",
        task_id="t1",
        agent_id="a1",
        event_type="test",
        content="hello",
    )
    ok = await s.append(evt)
    assert ok is True


# ------------------------------------------------------------------
# 5: PG-Fact insert (memory fallback)
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_pg_fact_insert():
    s = PostgresFactStore({"host": "localhost", "port": 5432, "database": "test"})
    fid = await s.insert(
        "facts",
        {
            "fact_id": "f1",
            "subject": "A",
            "predicate": "is",
            "object": "B",
            "namespace": "ns1",
            "agent_id": "a1",
        },
    )
    assert fid == "f1"


# ------------------------------------------------------------------
# 6: Qdrant insert (memory fallback)
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_qdrant_insert():
    s = QdrantVectorStore({"host": "localhost", "port": 6333})
    ok = await s.insert("vec1", [0.1] * 128, {"mem_id": "m1"})
    assert ok is True


# ------------------------------------------------------------------
# 7: Neo4j create_node (memory fallback)
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_neo4j_create_node():
    s = Neo4jGraphStore({"uri": "bolt://localhost:7687"})
    nid = await s.create_node("Person", {"name": "Test"})
    assert nid is not None


# ------------------------------------------------------------------
# 8: Neo4j create_relationship (memory fallback)
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_neo4j_create_relationship():
    s = Neo4jGraphStore({"uri": "bolt://localhost:7687"})
    n1 = await s.create_node("Person", {"name": "A"})
    n2 = await s.create_node("Person", {"name": "B"})
    ok = await s.create_relationship(n1, n2, "KNOWS", {"since": "2024"})
    assert ok is True
