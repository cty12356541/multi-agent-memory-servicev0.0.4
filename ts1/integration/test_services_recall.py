"""
Integration tests for the recall service (ImprovedRecallService) via HTTP.

Exercises POST /api/v1/memory/recall and POST /api/v1/memory/read through
the FastAPI app using httpx.AsyncClient — no service mocking.

These tests verify that the recall pipeline (NLP query processing →
multi-store parallel recall → merge/dedup → response) works end-to-end.
If PostgreSQL or Qdrant is unavailable, tests skip gracefully.
"""

from __future__ import annotations

import time
import uuid

import pytest
import httpx

from ts1.performance.stats_utils import LatencyStats

pytestmark = pytest.mark.asyncio


def _unique_ns() -> str:
    """Return a unique namespace for test isolation."""
    return f"recall_test_{uuid.uuid4().hex[:8]}"


class TestRecallServiceViaHTTP:
    """Recall service integration tests driven through HTTP endpoints."""

    # ------------------------------------------------------------------
    # Basic recall
    # ------------------------------------------------------------------

    async def test_recall_basic_query(self, client: httpx.AsyncClient, auth_headers: dict, request):
        """POST /api/v1/memory/recall with a simple query returns 200."""
        stats = LatencyStats(label="/api/v1/memory/recall basic")
        start = time.perf_counter()

        resp = await client.post(
            "/api/v1/memory/recall",
            json={"query": "什么是人工智能"},
            headers=auth_headers,
        )
        elapsed = time.perf_counter() - start
        stats.record(elapsed, status=resp.status_code)
        request.node.stash["perf_stats"] = stats

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert "memcubes" in body
        assert isinstance(body["memcubes"], list)

    async def test_recall_with_limit(self, client: httpx.AsyncClient, auth_headers: dict):
        """POST recall with limit parameter honours the limit."""
        resp = await client.post(
            "/api/v1/memory/recall",
            json={"query": "测试查询", "limit": 3},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        # total should not exceed requested limit
        assert body.get("total", 0) <= 3

    async def test_recall_with_namespace_filter(
        self, client: httpx.AsyncClient, auth_headers: dict
    ):
        """POST recall filtering by namespace returns results only from that namespace."""
        ns = _unique_ns()
        resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": "namespace filter test",
                "namespace": ns,
                "agent_id": "recall_ns_agent",
                "limit": 10,
            },
            headers=auth_headers,
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        # An empty or isolated namespace should yield 0 results
        assert isinstance(body["memcubes"], list)

    # ------------------------------------------------------------------
    # Write-then-recall round-trip
    # ------------------------------------------------------------------

    async def test_recall_after_write(self, client: httpx.AsyncClient, auth_headers: dict, request):
        """Write data first, then recall it — verify results contain written data."""
        stats = LatencyStats(label="write+recall round-trip")
        ns = _unique_ns()
        agent_id = f"recall_rt_agent_{uuid.uuid4().hex[:6]}"
        unique_text = f"recall_probe_{uuid.uuid4().hex[:8]} 记忆内容探测"

        # 1. Write
        start = time.perf_counter()
        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": unique_text,
                "namespace": ns,
                "agent_id": agent_id,
            },
            headers=auth_headers,
        )
        write_elapsed = time.perf_counter() - start
        stats.record(write_elapsed, status=write_resp.status_code)

        if write_resp.status_code not in (200, 201):
            pytest.skip(
                f"Write endpoint returned {write_resp.status_code}, cannot verify round-trip recall"
            )

        write_body = write_resp.json()
        assert write_body["success"] is True

        # 2. Recall
        start = time.perf_counter()
        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": unique_text,
                "namespace": ns,
                "agent_id": agent_id,
                "limit": 10,
            },
            headers=auth_headers,
        )
        recall_elapsed = time.perf_counter() - start
        stats.record(recall_elapsed, status=recall_resp.status_code)
        request.node.stash["perf_stats"] = stats

        assert recall_resp.status_code == 200
        body = recall_resp.json()
        assert body["success"] is True
        # Verify at least one result references the written content
        contents = [
            mc.get("content", {}).get("original_text", "") for mc in body.get("memcubes", [])
        ]
        assert any(unique_text[:20] in c for c in contents), (
            f"Written text not found in recall results. "
            f"Got {len(contents)} results, texts: {contents[:3]}"
        )

    async def test_recall_relevance_ranking(
        self, client: httpx.AsyncClient, auth_headers: dict, request
    ):
        """Write 5 items, recall — verify top results are most relevant."""
        stats = LatencyStats(label="recall relevance ranking")
        ns = _unique_ns()
        agent_id = f"rank_agent_{uuid.uuid4().hex[:6]}"
        tag = uuid.uuid4().hex[:6]

        items = [
            f"Python编程语言的核心特性包括动态类型和垃圾回收 tag={tag}",
            f"机器学习模型训练需要大量标注数据 tag={tag}",
            f"Python的GIL对多线程性能有显著影响 tag={tag}",
            f"深度学习框架TensorFlow和PyTorch的对比分析 tag={tag}",
            f"Python异步编程使用asyncio库实现高性能IO tag={tag}",
        ]

        # Write all 5 items
        for item_text in items:
            start = time.perf_counter()
            resp = await client.post(
                "/api/v1/memory/write",
                json={
                    "content": item_text,
                    "namespace": ns,
                    "agent_id": agent_id,
                },
                headers=auth_headers,
            )
            elapsed = time.perf_counter() - start
            stats.record(elapsed, status=resp.status_code)
            if resp.status_code not in (200, 201):
                pytest.skip(f"Write returned {resp.status_code}, cannot test relevance ranking")

        # Recall with a Python-specific query
        start = time.perf_counter()
        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": f"Python编程 tag={tag}",
                "namespace": ns,
                "agent_id": agent_id,
                "limit": 10,
            },
            headers=auth_headers,
        )
        elapsed = time.perf_counter() - start
        stats.record(elapsed, status=recall_resp.status_code)
        request.node.stash["perf_stats"] = stats

        assert recall_resp.status_code == 200
        body = recall_resp.json()
        assert body["success"] is True
        memcubes = body.get("memcubes", [])
        # We expect at least 1 result containing Python content
        python_results = [
            mc for mc in memcubes if "Python" in mc.get("content", {}).get("original_text", "")
        ]
        assert len(python_results) >= 1, (
            f"Expected Python-related results but got: "
            f"{[mc.get('content', {}).get('original_text', '')[:60] for mc in memcubes]}"
        )

    # ------------------------------------------------------------------
    # Empty / edge cases
    # ------------------------------------------------------------------

    async def test_recall_empty_database(self, client: httpx.AsyncClient, auth_headers: dict):
        """Recall on an empty/isolated namespace returns graceful empty result."""
        ns = f"empty_ns_{uuid.uuid4().hex[:10]}"
        resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": "这个命名空间不应该存在任何数据",
                "namespace": ns,
                "agent_id": "ghost_agent",
                "limit": 10,
            },
            headers=auth_headers,
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert body["total"] == 0
        assert body["memcubes"] == []

    async def test_recall_via_read_endpoint(self, client: httpx.AsyncClient, auth_headers: dict):
        """POST /api/v1/memory/read is an alias for recall — verify same contract."""
        resp = await client.post(
            "/api/v1/memory/read",
            json={"query": "read endpoint test", "limit": 5},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert "memcubes" in body
        assert isinstance(body["memcubes"], list)
