"""Integration tests — full pipeline with memory-fallback stores, no real backends."""

import asyncio

import pytest

from memory_service.services.write_router import WriteRouter
from memory_service.stores.short_term.redis_store import RedisShortTermStore
from memory_service.stores.mid_term.postgres_log_store import PostgresMidTermLogStore
from memory_service.stores.long_term_relational.postgres_fact_store import PostgresFactStore
from memory_service.stores.long_term_vector.qdrant_store import QdrantVectorStore
from memory_service.stores.long_term_graph.neo4j_store import Neo4jGraphStore
from nlp.memcube import MemCubeSchema, MemCubeContent


def _make_stores():
    return {
        "redis_store": RedisShortTermStore({"host": "localhost", "port": 6379}),
        "mid_term_log_store": PostgresMidTermLogStore(
            {"host": "localhost", "port": 5432, "database": "test"}
        ),
        "postgres_fact_store": PostgresFactStore(
            {"host": "localhost", "port": 5432, "database": "test"}
        ),
        "qdrant_store": QdrantVectorStore({"host": "localhost", "port": 6333}),
        "neo4j_store": Neo4jGraphStore({"uri": "bolt://localhost:7687"}),
    }


# ------------------------------------------------------------------
# 1: event type
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_full_pipeline_event_type():
    router = WriteRouter(stores=_make_stores())
    mc = MemCubeSchema(
        mem_id="dx_evt",
        type="event",
        content=MemCubeContent(
            original_text="event text", entities=["E1"], keywords=["evt"]
        ),
    )
    r = await router.route_write(
        "event text", mc, {"namespace": "ns1", "agent_id": "a1"}
    )
    assert r["success"] is True
    assert len(r["decision"]["target_stores"]) >= 2


# ------------------------------------------------------------------
# 2: knowledge type
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_full_pipeline_knowledge_type():
    router = WriteRouter(stores=_make_stores())
    mc = MemCubeSchema(
        mem_id="dx_kn",
        type="knowledge",
        content=MemCubeContent(original_text="knowledge"),
    )
    r = await router.route_write(
        "knowledge", mc, {"namespace": "ns1", "agent_id": "a1"}
    )
    assert r["success"] is True


# ------------------------------------------------------------------
# 3: with 3+ relations
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_full_pipeline_with_relations():
    router = WriteRouter(stores=_make_stores())
    mc = MemCubeSchema(
        mem_id="dx_rel",
        content=MemCubeContent(
            original_text="multi",
            entities=["A", "B", "C"],
            entity_types={"A": "PER", "B": "PER", "C": "PER"},
            relations=["A->talk->B", "B->own->C", "C->use->A"],
        ),
    )
    r = await router.route_write(
        "multi", mc, {"namespace": "ns1", "agent_id": "a1"}
    )
    assert r["success"] is True
    ts = r["decision"]["target_stores"]
    assert "postgres_fact_store" in ts
    assert "neo4j_store" in ts


# ------------------------------------------------------------------
# 4: empty relations
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_full_pipeline_empty_relations():
    router = WriteRouter(stores=_make_stores())
    mc = MemCubeSchema(
        mem_id="dx_empty",
        content=MemCubeContent(original_text="no rels"),
    )
    r = await router.route_write(
        "no rels", mc, {"namespace": "ns1", "agent_id": "a1"}
    )
    assert r["success"] is True
    assert "postgres_fact_store" not in r["decision"]["target_stores"]


# ------------------------------------------------------------------
# 5: concurrent writes
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_concurrent_writes():
    router = WriteRouter(stores=_make_stores())
    tasks = []
    for i in range(10):
        mc = MemCubeSchema(
            mem_id=f"dx_conc_{i}",
            content=MemCubeContent(original_text=f"concurrent {i}"),
        )
        tasks.append(
            router.route_write(
                f"concurrent {i}", mc, {"namespace": "ns1", "agent_id": "a1"}
            )
        )
    results = await asyncio.gather(*tasks)
    assert all(r["success"] for r in results)
    assert len(set(r["mem_id"] for r in results)) == 10
