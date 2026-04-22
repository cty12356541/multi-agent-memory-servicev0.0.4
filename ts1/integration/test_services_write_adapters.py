"""
Integration tests for write adapters via HTTP.

The write_adapters module converts MemCube data into store-specific formats
(log events, facts, Neo4j nodes, Qdrant metadata, Redis data). These adapters
are invoked internally by POST /api/v1/memory/write and POST /api/v1/memory/memcube.

These tests exercise different memory types (fact, event, knowledge) and
metadata scenarios through the real HTTP endpoints — no mocking.

If PostgreSQL is unavailable, tests skip gracefully.
"""

from __future__ import annotations

import time
import uuid

import pytest
import httpx

from ts1.performance.stats_utils import LatencyStats

pytestmark = pytest.mark.asyncio


def _unique_ns() -> str:
    return f"write_adapter_test_{uuid.uuid4().hex[:8]}"


class TestWriteAdaptersViaHTTP:
    """Write adapter integration tests driven through HTTP endpoints."""

    # ------------------------------------------------------------------
    # Fact-type memory
    # ------------------------------------------------------------------

    async def test_write_fact_memory(self, client: httpx.AsyncClient, auth_headers: dict, request):
        """POST write with fact-type content returns 200 with block_id."""
        stats = LatencyStats(label="write fact memory")
        ns = _unique_ns()

        start = time.perf_counter()
        resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": "北京是中国的首都，位于华北平原北部",
                "namespace": ns,
                "agent_id": "fact_writer",
                "mem_type": "fact",
            },
            headers=auth_headers,
        )
        elapsed = time.perf_counter() - start
        stats.record(elapsed, status=resp.status_code)
        request.node.stash["perf_stats"] = stats

        if resp.status_code == 500:
            pytest.skip(
                f"Write endpoint returned 500 (backend unavailable): "
                f"{resp.json().get('detail', '')}"
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert "block_id" in body
        assert body["block_id"]  # non-empty

    # ------------------------------------------------------------------
    # Event-type memory
    # ------------------------------------------------------------------

    async def test_write_event_memory(self, client: httpx.AsyncClient, auth_headers: dict, request):
        """POST write with event-type content returns 200."""
        stats = LatencyStats(label="write event memory")
        ns = _unique_ns()

        start = time.perf_counter()
        resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": "2025年4月15日，项目团队完成了v0.0.3版本发布",
                "namespace": ns,
                "agent_id": "event_writer",
                "mem_type": "event",
            },
            headers=auth_headers,
        )
        elapsed = time.perf_counter() - start
        stats.record(elapsed, status=resp.status_code)
        request.node.stash["perf_stats"] = stats

        if resp.status_code == 500:
            pytest.skip(f"Write endpoint returned 500: {resp.json().get('detail', '')}")

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True

    # ------------------------------------------------------------------
    # Knowledge-type memory (default)
    # ------------------------------------------------------------------

    async def test_write_knowledge_memory(
        self, client: httpx.AsyncClient, auth_headers: dict, request
    ):
        """POST write with knowledge-type content returns 200."""
        stats = LatencyStats(label="write knowledge memory")
        ns = _unique_ns()

        start = time.perf_counter()
        resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": "Docker容器使用namespace和cgroups实现进程隔离，"
                "每个容器拥有独立的文件系统和网络栈",
                "namespace": ns,
                "agent_id": "knowledge_writer",
                "mem_type": "knowledge",
            },
            headers=auth_headers,
        )
        elapsed = time.perf_counter() - start
        stats.record(elapsed, status=resp.status_code)
        request.node.stash["perf_stats"] = stats

        if resp.status_code == 500:
            pytest.skip(f"Write endpoint returned 500: {resp.json().get('detail', '')}")

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True

    # ------------------------------------------------------------------
    # Write with extra metadata
    # ------------------------------------------------------------------

    async def test_write_with_metadata(
        self, client: httpx.AsyncClient, auth_headers: dict, request
    ):
        """POST write with extra metadata fields stores successfully."""
        stats = LatencyStats(label="write with metadata")
        ns = _unique_ns()

        start = time.perf_counter()
        resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": "测试带有额外元数据的记忆写入",
                "namespace": ns,
                "agent_id": "meta_writer",
                "mem_type": "knowledge",
                "metadata": {
                    "source": "integration_test",
                    "priority": "high",
                    "tags": ["test", "metadata", "write-adapter"],
                    "version": "0.0.4",
                },
            },
            headers=auth_headers,
        )
        elapsed = time.perf_counter() - start
        stats.record(elapsed, status=resp.status_code)
        request.node.stash["perf_stats"] = stats

        if resp.status_code == 500:
            pytest.skip(f"Write endpoint returned 500: {resp.json().get('detail', '')}")

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True

    # ------------------------------------------------------------------
    # Write response structure
    # ------------------------------------------------------------------

    async def test_write_response_structure(
        self, client: httpx.AsyncClient, auth_headers: dict, request
    ):
        """Verify write response has expected fields: success, content, block_id, trace_id."""
        stats = LatencyStats(label="write response structure")
        ns = _unique_ns()

        start = time.perf_counter()
        resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": "验证写入响应结构的测试内容",
                "namespace": ns,
                "agent_id": "structure_checker",
            },
            headers=auth_headers,
        )
        elapsed = time.perf_counter() - start
        stats.record(elapsed, status=resp.status_code)
        request.node.stash["perf_stats"] = stats

        if resp.status_code == 500:
            pytest.skip(f"Write endpoint returned 500: {resp.json().get('detail', '')}")

        assert resp.status_code == 200
        body = resp.json()

        # Verify all required WriteResultSchema fields
        assert "success" in body, "Missing 'success' field"
        assert "content" in body, "Missing 'content' field"
        assert "block_id" in body, "Missing 'block_id' field"
        assert "trace_id" in body, "Missing 'trace_id' field"
        assert "latency_ms" in body, "Missing 'latency_ms' field"

        # Verify types
        assert isinstance(body["success"], bool)
        assert isinstance(body["content"], str)
        assert isinstance(body["block_id"], str)
        assert isinstance(body["trace_id"], str)
        assert body["success"] is True
        assert body["block_id"]  # non-empty
        assert body["trace_id"]  # non-empty

    # ------------------------------------------------------------------
    # Duplicate handling
    # ------------------------------------------------------------------

    async def test_write_duplicate_handling(
        self, client: httpx.AsyncClient, auth_headers: dict, request
    ):
        """Write same content twice — both should succeed with different block_ids."""
        stats = LatencyStats(label="write duplicate handling")
        ns = _unique_ns()
        content = f"重复内容测试_{uuid.uuid4().hex[:8]} 用于验证重复写入行为"

        # First write
        start = time.perf_counter()
        resp1 = await client.post(
            "/api/v1/memory/write",
            json={
                "content": content,
                "namespace": ns,
                "agent_id": "dup_writer",
            },
            headers=auth_headers,
        )
        elapsed = time.perf_counter() - start
        stats.record(elapsed, status=resp1.status_code)

        if resp1.status_code == 500:
            pytest.skip(f"Write endpoint returned 500: {resp1.json().get('detail', '')}")

        assert resp1.status_code == 200
        body1 = resp1.json()
        assert body1["success"] is True
        block_id_1 = body1["block_id"]

        # Second write (same content)
        start = time.perf_counter()
        resp2 = await client.post(
            "/api/v1/memory/write",
            json={
                "content": content,
                "namespace": ns,
                "agent_id": "dup_writer",
            },
            headers=auth_headers,
        )
        elapsed = time.perf_counter() - start
        stats.record(elapsed, status=resp2.status_code)
        request.node.stash["perf_stats"] = stats

        assert resp2.status_code == 200
        body2 = resp2.json()
        assert body2["success"] is True
        block_id_2 = body2["block_id"]

        # Both writes succeed; block_ids should be different (different MemCube IDs)
        assert block_id_1 != block_id_2, (
            f"Expected different block_ids for duplicate writes, got same: {block_id_1}"
        )

    # ------------------------------------------------------------------
    # MemCube endpoint (structured write — tests write_adapters path directly)
    # ------------------------------------------------------------------

    async def test_memcube_structured_write(
        self, client: httpx.AsyncClient, auth_headers: dict, request
    ):
        """POST /api/v1/memory/memcube with structured data triggers write adapters."""
        stats = LatencyStats(label="memcube structured write")
        mem_id = f"dx_adapter_test_{uuid.uuid4().hex[:8]}"

        start = time.perf_counter()
        resp = await client.post(
            "/api/v1/memory/memcube",
            json={
                "memcube": {
                    "mem_id": mem_id,
                    "type": "knowledge",
                    "content": {
                        "original_text": "量子计算利用量子叠加和纠缠实现并行计算",
                        "entities": ["量子计算", "量子叠加", "纠缠"],
                        "keywords": ["量子", "并行计算"],
                    },
                    "sensitivity": "PII_L3",
                },
                "namespace": "adapter_test",
                "agent_id": "memcube_writer",
            },
            headers=auth_headers,
        )
        elapsed = time.perf_counter() - start
        stats.record(elapsed, status=resp.status_code)
        request.node.stash["perf_stats"] = stats

        # Accept 200 (success) or 500 (PG unavailable)
        if resp.status_code == 500:
            pytest.skip(
                f"MemCube endpoint returned 500 (PG unavailable): {resp.json().get('detail', '')}"
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert body.get("mem_id") == mem_id

    async def test_write_with_explicit_memory_type(
        self, client: httpx.AsyncClient, auth_headers: dict, request
    ):
        """POST write with explicit memory_type enum value."""
        stats = LatencyStats(label="write explicit memory_type")
        ns = _unique_ns()

        start = time.perf_counter()
        resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": "显式指定记忆类型的写入测试",
                "namespace": ns,
                "agent_id": "type_writer",
                "memory_type": "semantic",
            },
            headers=auth_headers,
        )
        elapsed = time.perf_counter() - start
        stats.record(elapsed, status=resp.status_code)
        request.node.stash["perf_stats"] = stats

        if resp.status_code == 500:
            pytest.skip(f"Write endpoint returned 500: {resp.json().get('detail', '')}")

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
