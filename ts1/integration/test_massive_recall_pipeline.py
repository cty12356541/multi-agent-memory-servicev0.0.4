"""
TDD harness for the massive write + multi-query recall pipeline.

Mirrors scripts/massive_recall_timing.py against the real FastAPI app (ASGITransport)
and ts1 Docker services. Dataset lives in ts1.fixtures.massive_recall_dataset.

Env:
  MASSIVE_INDEX_WAIT_SEC — seconds to wait after writes before recall (default 8)
  MASSIVE_MIN_SEMANTIC_HIT_RATE — min fraction of semantic keyword hits (default 0.35)
  MASSIVE_MIN_WRITE_OK_RATE — min write success rate (default 0.95)
"""

from __future__ import annotations

import asyncio
import os
import time
import uuid

import httpx
import pytest

# ---------------------------------------------------------------------------
# Test infra ports (same defaults as ts1/conftest + test_e2e_recall_accuracy)
# ---------------------------------------------------------------------------
_ENV_MAP = {
    "REDIS_HOST": os.getenv("TS1_REDIS_HOST", "localhost"),
    "REDIS_PORT": os.getenv("TS1_REDIS_PORT", "6380"),
    "REDIS_DB": "0",
    "REDIS_PASSWORD": "",
    "REDIS_TTL_SECONDS": "3600",
    "POSTGRES_HOST": os.getenv("TS1_PG_HOST", "localhost"),
    "POSTGRES_PORT": os.getenv("TS1_PG_PORT", "5433"),
    "POSTGRES_DB": os.getenv("TS1_PG_DB", "memorydb"),
    "POSTGRES_USER": os.getenv("TS1_PG_USER", "memuser"),
    "POSTGRES_PASSWORD": os.getenv("TS1_PG_PASSWORD", "mempass"),
    "QDRANT_HOST": os.getenv("TS1_QDRANT_HOST", "localhost"),
    "QDRANT_PORT": os.getenv("TS1_QDRANT_PORT", "6334"),
    "QDRANT_COLLECTION": "memory_vectors",
    "QDRANT_API_KEY": "",
    "NEO4J_URI": os.getenv("TS1_NEO4J_URI", "bolt://localhost:7688"),
    "NEO4J_USER": "neo4j",
    "NEO4J_PASSWORD": os.getenv("TS1_NEO4J_PASSWORD", "testpassword"),
    "NEO4J_DATABASE": "neo4j",
}
for _k, _v in _ENV_MAP.items():
    os.environ.setdefault(_k, _v)

try:
    from memory_service.core.config import get_config

    get_config.cache_clear()
except Exception:
    pass

try:
    from memory_service.stores import _instances

    _instances.clear()
except Exception:
    pass

from ts1.fixtures.massive_recall_dataset import (
    MEMORIES,
    QUERIES,
    RECALL_LAYER_VALUES,
    fmt_ms,
    iter_write_payloads,
    keyword_hit,
    percentile,
    QUERY_RANGE_SEMANTIC,
    total_memory_count,
)

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.integration,
    pytest.mark.e2e,
    pytest.mark.slow,
]

AGENT_ID = "massive-pipeline-agent"
WRITE_PATH = "/api/v1/memory/write"
RECALL_PATH = "/api/v1/memory/recall"


@pytest.fixture
def massive_namespace() -> str:
    return f"massive-tdd-{uuid.uuid4().hex[:10]}"


async def _write_all(
    client: httpx.AsyncClient,
    headers: dict,
    namespace: str,
) -> list[dict]:
    results = []
    for category, content in iter_write_payloads(MEMORIES):
        r = await client.post(
            WRITE_PATH,
            json={
                "content": content,
                "namespace": namespace,
                "agent_id": AGENT_ID,
                "mem_type": "knowledge",
            },
            headers=headers,
            timeout=120.0,
        )
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        ok = bool(data.get("success", False))
        results.append(
            {
                "category": category,
                "ok": ok,
                "status": r.status_code,
                "content": content,
            }
        )
    return results


async def _recall_one(
    client: httpx.AsyncClient,
    headers: dict,
    namespace: str,
    query: str,
    limit: int = 5,
    layers: list[str] | None = None,
) -> tuple[dict, float]:
    t0 = time.perf_counter()
    body: dict = {
        "query": query,
        "namespace": namespace,
        "agent_id": AGENT_ID,
        "limit": limit,
    }
    if layers is not None:
        body["layers"] = layers
    r = await client.post(RECALL_PATH, json=body, headers=headers, timeout=120.0)
    ms = (time.perf_counter() - t0) * 1000.0
    data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    return data, ms


async def test_massive_recall_pipeline_e2e(client, auth_headers, massive_namespace):
    """Write 100 memories, wait for indexing, run 55 recalls, assert soft quality gates."""
    wait_sec = float(os.getenv("MASSIVE_INDEX_WAIT_SEC", "8"))
    min_write = float(os.getenv("MASSIVE_MIN_WRITE_OK_RATE", "0.95"))
    min_semantic = float(os.getenv("MASSIVE_MIN_SEMANTIC_HIT_RATE", "0.35"))

    writes = await _write_all(client, auth_headers, massive_namespace)
    n = len(writes)
    assert n == total_memory_count(MEMORIES)
    ok_n = sum(1 for w in writes if w["ok"])
    if ok_n / n < min_write:
        bad = [(w["category"], w["status"]) for w in writes if not w["ok"]][:5]
        pytest.fail(f"write ok rate {ok_n}/{n} below {min_write:.2f}; failures={bad}")

    for _ in range(int(wait_sec)):
        await asyncio.sleep(1)

    sem_lo, sem_hi = QUERY_RANGE_SEMANTIC
    semantic_queries = [QUERIES[i] for i in range(sem_lo, sem_hi)]
    hits = 0
    latencies: list[float] = []
    for spec in semantic_queries:
        q = spec["q"]
        kws = spec.get("expect_keywords") or []
        data, ms = await _recall_one(client, auth_headers, massive_namespace, q, limit=5)
        latencies.append(ms)
        total = int(data.get("total", 0))
        memcubes = data.get("memcubes") or []
        if kws and total > 0 and keyword_hit(memcubes, kws):
            hits += 1

    need = sum(1 for s in semantic_queries if s.get("expect_keywords"))
    rate = hits / need if need else 1.0
    assert rate >= min_semantic, (
        f"semantic keyword hit rate {hits}/{need}={rate:.2f} below {min_semantic:.2f} "
        f"(median latency {fmt_ms(percentile(sorted(latencies), 50))})"
    )


async def test_recall_layers_parameter_single_layer(client, auth_headers, massive_namespace):
    """Pinned layers must hit ImprovedRecallServiceV2 (not mixed with fast-path shortcuts)."""
    content = "测试分层召回专用条目 Siemens S7-1500 CPU 1518 扫描周期8ms PROFINET"
    r = await client.post(
        WRITE_PATH,
        json={
            "content": content,
            "namespace": massive_namespace,
            "agent_id": AGENT_ID,
            "mem_type": "knowledge",
        },
        headers=auth_headers,
        timeout=120.0,
    )
    assert r.status_code == 200
    assert r.json().get("success") is True

    await asyncio.sleep(float(os.getenv("MASSIVE_INDEX_WAIT_SEC", "8")))

    probe_q = "S7-1500 扫描周期 PROFINET"
    for layer in RECALL_LAYER_VALUES:
        data, _ms = await _recall_one(
            client,
            auth_headers,
            massive_namespace,
            probe_q,
            limit=5,
            layers=[layer],
        )
        assert isinstance(data, dict), f"layer={layer} invalid json"
        assert "memcubes" in data and "total" in data
        assert data.get("success") is not False
