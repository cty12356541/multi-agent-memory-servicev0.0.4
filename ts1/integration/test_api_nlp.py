"""
Integration tests for NLP API endpoints (nlp_routes.py).

Covers: POST /process, POST /query, POST /chunk, POST /filter,
        GET /health, POST /stream (SSE).
"""

from __future__ import annotations

import pytest
import httpx

pytestmark = pytest.mark.asyncio


# ============================================================================
# POST /api/v1/nlp/process
# ============================================================================


class TestNLPProcess:
    async def test_process_200(self, client: httpx.AsyncClient, auth_headers):
        payload = {
            "text": "张三在北京参加了人工智能技术峰会",
            "mem_type": "knowledge",
            "extract_relations": True,
        }
        resp = await client.post(
            "/api/v1/nlp/process", json=payload, headers=auth_headers
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert "memcubes" in body
        assert isinstance(body["memcubes"], list)
        assert "chunk_count" in body
        assert "total_entities" in body
        assert "total_keywords" in body

    async def test_process_returns_memcube_data(self, client: httpx.AsyncClient, auth_headers):
        payload = {
            "text": "李四昨天完成了项目报告并提交给王经理审批",
            "mem_type": "event",
        }
        resp = await client.post(
            "/api/v1/nlp/process", json=payload, headers=auth_headers
        )
        assert resp.status_code == 200
        body = resp.json()
        if body["memcubes"]:
            mc = body["memcubes"][0]
            assert "mem_id" in mc or "content" in mc

    async def test_process_no_auth_401(self, client: httpx.AsyncClient):
        payload = {"text": "test"}
        resp = await client.post("/api/v1/nlp/process", json=payload)
        assert resp.status_code == 401

    async def test_process_missing_text_422(self, client: httpx.AsyncClient, auth_headers):
        resp = await client.post(
            "/api/v1/nlp/process", json={}, headers=auth_headers
        )
        assert resp.status_code == 422

    async def test_process_different_mem_types(self, client: httpx.AsyncClient, auth_headers):
        for mem_type in ("knowledge", "event", "preference", "parameter"):
            payload = {"text": "测试文本内容", "mem_type": mem_type}
            resp = await client.post(
                "/api/v1/nlp/process", json=payload, headers=auth_headers
            )
            assert resp.status_code == 200


# ============================================================================
# POST /api/v1/nlp/query
# ============================================================================


class TestNLPQuery:
    async def test_query_200(self, client: httpx.AsyncClient, auth_headers):
        payload = {"query": "张三最近参加了哪些会议？"}
        resp = await client.post(
            "/api/v1/nlp/query", json=payload, headers=auth_headers
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert "original" in body
        assert "entities" in body
        assert "rewritten" in body
        assert isinstance(body["entities"], list)
        assert isinstance(body["filters"], dict)

    async def test_query_extracts_actions(self, client: httpx.AsyncClient, auth_headers):
        payload = {"query": "查找上周创建的所有项目文档"}
        resp = await client.post(
            "/api/v1/nlp/query", json=payload, headers=auth_headers
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "actions" in body
        assert isinstance(body["actions"], list)

    async def test_query_no_auth_401(self, client: httpx.AsyncClient):
        payload = {"query": "test"}
        resp = await client.post("/api/v1/nlp/query", json=payload)
        assert resp.status_code == 401

    async def test_query_missing_query_422(self, client: httpx.AsyncClient, auth_headers):
        resp = await client.post("/api/v1/nlp/query", json={}, headers=auth_headers)
        assert resp.status_code == 422


# ============================================================================
# POST /api/v1/nlp/chunk
# ============================================================================


class TestNLPChunk:
    async def test_chunk_200(self, client: httpx.AsyncClient, auth_headers):
        payload = {
            "text": "第一段内容。这是关于人工智能的讨论。第二段内容。这是关于深度学习的讨论。",
            "chunk_size": 100,
            "chunk_overlap": 10,
        }
        resp = await client.post(
            "/api/v1/nlp/chunk", json=payload, headers=auth_headers
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert "chunks" in body
        assert "total_chunks" in body
        assert body["total_chunks"] >= 0

    async def test_chunk_returns_text_fields(self, client: httpx.AsyncClient, auth_headers):
        payload = {
            "text": "这是一个测试文本，用于验证分块功能是否正常工作。",
            "chunk_size": 200,
        }
        resp = await client.post(
            "/api/v1/nlp/chunk", json=payload, headers=auth_headers
        )
        assert resp.status_code == 200
        body = resp.json()
        if body["chunks"]:
            assert "text" in body["chunks"][0]

    async def test_chunk_no_auth_401(self, client: httpx.AsyncClient):
        payload = {"text": "test"}
        resp = await client.post("/api/v1/nlp/chunk", json=payload)
        assert resp.status_code == 401

    async def test_chunk_missing_text_422(self, client: httpx.AsyncClient, auth_headers):
        resp = await client.post("/api/v1/nlp/chunk", json={}, headers=auth_headers)
        assert resp.status_code == 422


# ============================================================================
# POST /api/v1/nlp/filter
# ============================================================================


class TestNLPFilter:
    async def test_filter_200(self, client: httpx.AsyncClient, auth_headers):
        payload = {
            "entities": ["张三", "北京"],
            "keywords": ["人工智能"],
        }
        resp = await client.post(
            "/api/v1/nlp/filter", json=payload, headers=auth_headers
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert "filters" in body
        assert isinstance(body["filters"], dict)

    async def test_filter_with_time_range(self, client: httpx.AsyncClient, auth_headers):
        payload = {
            "entities": ["项目"],
            "time_range": {"start": "2025-01-01", "end": "2025-12-31"},
            "keywords": ["报告"],
        }
        resp = await client.post(
            "/api/v1/nlp/filter", json=payload, headers=auth_headers
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True

    async def test_filter_empty_200(self, client: httpx.AsyncClient, auth_headers):
        # All fields optional
        resp = await client.post(
            "/api/v1/nlp/filter", json={}, headers=auth_headers
        )
        assert resp.status_code == 200

    async def test_filter_no_auth_401(self, client: httpx.AsyncClient):
        payload = {"entities": ["test"]}
        resp = await client.post("/api/v1/nlp/filter", json=payload)
        assert resp.status_code == 401


# ============================================================================
# GET /api/v1/nlp/health
# ============================================================================


class TestNLPHealth:
    async def test_nlp_health_200(self, client: httpx.AsyncClient, auth_headers):
        resp = await client.get("/api/v1/nlp/health", headers=auth_headers)
        assert resp.status_code == 200
        body = resp.json()
        assert "status" in body
        assert body["status"] in ("healthy", "loading", "error")

    async def test_nlp_health_has_model_info(self, client: httpx.AsyncClient, auth_headers):
        resp = await client.get("/api/v1/nlp/health", headers=auth_headers)
        body = resp.json()
        # Should have model field or error
        assert "model" in body or "error" in body

    async def test_nlp_health_no_auth_401(self, client: httpx.AsyncClient):
        resp = await client.get("/api/v1/nlp/health")
        assert resp.status_code == 401


# ============================================================================
# POST /api/v1/nlp/stream — SSE
# ============================================================================


class TestNLPStream:
    async def test_stream_sse_content_type(self, client: httpx.AsyncClient, auth_headers):
        payload = {"text": "测试NLP流式处理"}
        resp = await client.post(
            "/api/v1/nlp/stream", json=payload, headers=auth_headers
        )
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers.get("content-type", "")

    async def test_stream_yields_data_lines(self, client: httpx.AsyncClient, auth_headers):
        payload = {"text": "流式NLP测试文本"}
        resp = await client.post(
            "/api/v1/nlp/stream", json=payload, headers=auth_headers
        )
        text = resp.text
        data_lines = [line for line in text.split("\n") if line.startswith("data: ")]
        assert len(data_lines) > 0

    async def test_stream_contains_event_fields(self, client: httpx.AsyncClient, auth_headers):
        import json
        payload = {"text": "测试事件字段"}
        resp = await client.post(
            "/api/v1/nlp/stream", json=payload, headers=auth_headers
        )
        text = resp.text
        data_lines = [line for line in text.split("\n") if line.startswith("data: ")]
        events = []
        for line in data_lines:
            try:
                obj = json.loads(line[len("data: "):])
                events.append(obj)
            except json.JSONDecodeError:
                pass
        event_names = [e.get("event") for e in events]
        # Should have at least 'phase' and 'ping' events
        assert "phase" in event_names or "ping" in event_names

    async def test_stream_no_auth_401(self, client: httpx.AsyncClient):
        payload = {"text": "test"}
        resp = await client.post("/api/v1/nlp/stream", json=payload)
        assert resp.status_code == 401

    async def test_stream_missing_text_422(self, client: httpx.AsyncClient, auth_headers):
        resp = await client.post(
            "/api/v1/nlp/stream", json={}, headers=auth_headers
        )
        assert resp.status_code == 422
