"""
ts1/smoke_test.py — Verify all test infrastructure services are reachable.

Requires docker-compose.yml.test services to be running:
    docker-compose -f docker-compose.yml.test up -d

Run:
    pytest ts1/smoke_test.py -v
"""

from __future__ import annotations

import pytest


# ---------------------------------------------------------------------------
# 1. Redis
# ---------------------------------------------------------------------------

def test_redis_connection(redis_client):
    """Redis on port 6380 should respond to PING."""
    pong = redis_client.ping()
    assert pong is True, "Redis PING did not return True"


def test_redis_set_get(redis_client):
    """Basic SET/GET round-trip on test Redis."""
    key = "ts1:smoke:test_key"
    redis_client.set(key, "hello_ts1", ex=60)
    value = redis_client.get(key)
    assert value == "hello_ts1"
    redis_client.delete(key)


# ---------------------------------------------------------------------------
# 2. PostgreSQL
# ---------------------------------------------------------------------------

def test_postgres_connection(pg_pool):
    """PostgreSQL on port 5433 should answer SELECT 1."""
    import asyncio

    async def _check():
        async with pg_pool.acquire() as conn:
            val = await conn.fetchval("SELECT 1")
            return val

    loop = asyncio.new_event_loop()
    try:
        result = loop.run_until_complete(_check())
        assert result == 1
    finally:
        loop.close()


# ---------------------------------------------------------------------------
# 3. Qdrant
# ---------------------------------------------------------------------------

def test_qdrant_connection(qdrant_client):
    """Qdrant on port 6334 should list collections without error."""
    collections = qdrant_client.get_collections()
    assert collections is not None, "Qdrant get_collections returned None"


# ---------------------------------------------------------------------------
# 4. Neo4j
# ---------------------------------------------------------------------------

def test_neo4j_connection(neo4j_driver):
    """Neo4j on port 7688 should execute a simple Cypher query."""
    with neo4j_driver.session() as session:
        result = session.run("RETURN 1 AS value")
        record = result.single()
        assert record is not None
        assert record["value"] == 1


# ---------------------------------------------------------------------------
# 5. HanLP loadable
# ---------------------------------------------------------------------------

def test_hanlp_loadable():
    """HanLP ELECTRA_SMALL model should load and tokenize Chinese text."""
    from nlp.hanlp_engine import HanLPEngine

    engine = HanLPEngine()
    engine.load()
    assert engine.is_loaded(), "HanLP engine did not load"

    tokens = engine.tokenize("张三在北京参加技术会议")
    assert len(tokens) > 0, "Tokenization returned no tokens"
    token_texts = [t[0] for t in tokens]
    assert "张三" in token_texts, f"Expected '张三' in tokens, got {token_texts}"


# ---------------------------------------------------------------------------
# 6. Data factory smoke test
# ---------------------------------------------------------------------------

def test_data_factory_produces_valid_memcube(make_memcube):
    """The make_memcube factory fixture should produce a well-formed dict."""
    cube = make_memcube()
    assert "mem_id" in cube
    assert cube["mem_id"].startswith("dx_")
    assert "content" in cube
    assert "original_text" in cube["content"]
    assert len(cube["content"]["entities"]) > 0


def test_namespace_factory(make_namespace):
    """The make_namespace factory should produce valid namespace strings."""
    ns = make_namespace(tenant="acme", workspace="dev", team="nlp")
    assert ns == "acme/dev/nlp"

    ns_simple = make_namespace(tenant="acme", workspace="dev")
    assert ns_simple == "acme/dev"
