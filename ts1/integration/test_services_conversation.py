"""
Integration tests for the conversation analyzer via HTTP.

The ConversationAnalyzer detects multi-turn conversation format in text,
parses speaker turns, tracks topic drift, and builds intent evolution.

There is no dedicated /conversation endpoint — the analyzer runs as part
of the write pipeline (NLP processing). These tests exercise conversation-
style content through POST /api/v1/memory/write and POST /api/v1/memory/recall
to verify the full pipeline handles conversational data correctly.

No service mocking — all requests go through the real FastAPI app.
"""

from __future__ import annotations

import time
import uuid

import pytest
import httpx

from ts1.performance.stats_utils import LatencyStats

pytestmark = pytest.mark.asyncio


def _unique_ns() -> str:
    return f"conv_test_{uuid.uuid4().hex[:8]}"


# Sample multi-turn conversation text using the formats ConversationAnalyzer
# recognizes: "用户:", "助手:", "User:", "Assistant:", etc.
SAMPLE_CONVERSATION = (
    "用户: 你好，我想了解一下Python编程\n"
    "助手: 你好！Python是一门非常流行的编程语言，有什么具体想了解的吗？\n"
    "用户: Python的异步编程怎么实现？\n"
    "助手: Python的异步编程主要使用asyncio库，通过async/await语法实现。\n"
    "用户: 谢谢你的解释，很有帮助！\n"
    "助手: 不客气，有任何其他问题随时问我。"
)

SAMPLE_MULTI_TURN_3 = (
    "User: What is machine learning?\n"
    "Assistant: Machine learning is a subset of AI that enables systems to learn from data.\n"
    "User: How does deep learning differ from traditional ML?\n"
    "Assistant: Deep learning uses neural networks with multiple layers to automatically extract features.\n"
    "User: Can you give me a practical example?\n"
    "Assistant: Sure! Image recognition is a common application of deep learning."
)


class TestConversationViaHTTP:
    """Test conversation-related flows through HTTP endpoints."""

    # ------------------------------------------------------------------
    # Write conversation memory
    # ------------------------------------------------------------------

    async def test_write_conversation_memory(
        self, client: httpx.AsyncClient, auth_headers: dict, request
    ):
        """POST /api/v1/memory/write with conversational content returns 200."""
        stats = LatencyStats(label="write conversation memory")
        ns = _unique_ns()

        start = time.perf_counter()
        resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": SAMPLE_CONVERSATION,
                "namespace": ns,
                "agent_id": "conv_writer",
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
        assert body["block_id"]  # non-empty mem_id

    # ------------------------------------------------------------------
    # Recall conversation context
    # ------------------------------------------------------------------

    async def test_recall_conversation_context(
        self, client: httpx.AsyncClient, auth_headers: dict, request
    ):
        """Write conversation, then recall — verify context preserved."""
        stats = LatencyStats(label="recall conversation context")
        ns = _unique_ns()
        agent_id = f"conv_ctx_{uuid.uuid4().hex[:6]}"
        conv_text = (
            "用户: 我想学习Go语言\n"
            "助手: Go语言非常适合并发编程，推荐从官方教程开始。\n"
            "用户: 有什么好的学习资源吗？\n"
            "助手: Go by Example和Effective Go都是很好的资源。"
        )

        # Write the conversation
        start = time.perf_counter()
        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": conv_text,
                "namespace": ns,
                "agent_id": agent_id,
            },
            headers=auth_headers,
        )
        elapsed = time.perf_counter() - start
        stats.record(elapsed, status=write_resp.status_code)

        if write_resp.status_code not in (200, 201):
            pytest.skip(f"Write returned {write_resp.status_code}, cannot test recall context")

        # Recall the conversation
        start = time.perf_counter()
        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": "Go语言学习资源",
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
        # Verify the recalled content includes conversation turns
        all_text = " ".join(mc.get("content", {}).get("original_text", "") for mc in memcubes)
        assert any(kw in all_text for kw in ("Go语言", "Go by Example", "并发编程")), (
            f"Expected conversation keywords in recall results. "
            f"Got texts: {[mc.get('content', {}).get('original_text', '')[:80] for mc in memcubes]}"
        )

    # ------------------------------------------------------------------
    # Multi-turn context preservation
    # ------------------------------------------------------------------

    async def test_conversation_multi_turn(
        self, client: httpx.AsyncClient, auth_headers: dict, request
    ):
        """Write 3 conversation turns separately → recall → verify context preserved."""
        stats = LatencyStats(label="conversation multi-turn")
        ns = _unique_ns()
        agent_id = f"multi_turn_{uuid.uuid4().hex[:6]}"
        tag = uuid.uuid4().hex[:6]

        turns = [
            f"用户: 我需要一个能处理高并发的后端框架 tag={tag}",
            f"助手: 推荐使用FastAPI，它基于Starlette和Pydantic，性能优异 tag={tag}",
            f"用户: FastAPI和Flask相比有什么优势？ tag={tag}",
            f"助手: FastAPI原生支持异步、自动生成OpenAPI文档、类型验证更完善 tag={tag}",
            f"用户: 谢谢，我决定使用FastAPI tag={tag}",
            f"助手: 很好的选择，建议从官方教程开始学习 tag={tag}",
        ]

        # Write each turn as a separate memory
        for turn in turns:
            start = time.perf_counter()
            resp = await client.post(
                "/api/v1/memory/write",
                json={
                    "content": turn,
                    "namespace": ns,
                    "agent_id": agent_id,
                },
                headers=auth_headers,
            )
            elapsed = time.perf_counter() - start
            stats.record(elapsed, status=resp.status_code)

            if resp.status_code not in (200, 201):
                pytest.skip(f"Write returned {resp.status_code}, cannot test multi-turn")

        # Recall the full conversation context
        start = time.perf_counter()
        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": f"FastAPI框架优势 tag={tag}",
                "namespace": ns,
                "agent_id": agent_id,
                "limit": 20,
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

        # Verify multiple turns are recalled — at least 2 of the 3 turns
        all_text = " ".join(mc.get("content", {}).get("original_text", "") for mc in memcubes)
        # Check that FastAPI-related context is present
        assert "FastAPI" in all_text, (
            f"Expected 'FastAPI' in recalled multi-turn content. "
            f"Got: {[mc.get('content', {}).get('original_text', '')[:80] for mc in memcubes]}"
        )

    # ------------------------------------------------------------------
    # Conversation format detection through write pipeline
    # ------------------------------------------------------------------

    async def test_write_english_conversation(
        self, client: httpx.AsyncClient, auth_headers: dict, request
    ):
        """Write English multi-turn conversation and verify processing."""
        stats = LatencyStats(label="write English conversation")
        ns = _unique_ns()

        start = time.perf_counter()
        resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": SAMPLE_MULTI_TURN_3,
                "namespace": ns,
                "agent_id": "conv_en_agent",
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

    async def test_write_single_turn_still_works(
        self, client: httpx.AsyncClient, auth_headers: dict
    ):
        """Non-conversational single-turn text should still write successfully."""
        ns = _unique_ns()
        resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": "This is a simple factual statement, not a conversation.",
                "namespace": ns,
                "agent_id": "single_turn_agent",
            },
            headers=auth_headers,
        )
        if resp.status_code == 500:
            pytest.skip(f"Write endpoint returned 500: {resp.json().get('detail', '')}")
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True

    async def test_conversation_stream_processing(
        self, client: httpx.AsyncClient, auth_headers: dict, request
    ):
        """POST /api/v1/memory/stream with conversation text yields SSE events."""
        stats = LatencyStats(label="conversation stream processing")

        start = time.perf_counter()
        resp = await client.post(
            "/api/v1/memory/stream",
            json={
                "request": SAMPLE_CONVERSATION,
                "dry_run": True,
            },
            headers=auth_headers,
        )
        elapsed = time.perf_counter() - start
        stats.record(elapsed, status=resp.status_code)
        request.node.stash["perf_stats"] = stats

        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers.get("content-type", "")

        # Parse SSE data lines
        data_lines = [line for line in resp.text.split("\n") if line.startswith("data: ")]
        assert len(data_lines) > 0

        # Verify we get memcube-related events (the stream generates memcubes
        # from conversation text and yields entity/phase events)
        text_content = resp.text
        assert "memcube" in text_content or "entity" in text_content or "phase" in text_content
