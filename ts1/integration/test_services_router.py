"""
Integration tests for RouterService.

RouterService decides fast vs standard path based on query characteristics.
Tests cover: should_use_fast_path logic, route_request for simple vs complex
queries, quality validation, stats tracking, and RequestClassifier.
"""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from memory_service.core.constants import MemoryType
from memory_service.core.exceptions import FastPathError
from memory_service.domain.entities.memory import MemoryBlock
from memory_service.domain.entities.request_context import RequestContext
from memory_service.services.router_service import RouterService, RequestClassifier


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def ctx() -> RequestContext:
    return RequestContext.create(
        tenant_id="t1",
        workspace_id="ws1",
        agent_name="agent1",
    )


def _make_blocks(n: int = 5, confidence: float = 0.85, content_prefix: str = "data") -> list:
    """Create n MemoryBlock instances with overlapping content for keyword match."""
    return [
        MemoryBlock(
            rank=i,
            memory_type=MemoryType.LONG_TERM_VECTOR,
            title=f"block_{i}",
            content=f"{content_prefix} item {i} with keyword match",
            reason="test",
            confidence=confidence,
            created_at=datetime.now(timezone.utc),
            namespace="t1/ws1/agent1",
        )
        for i in range(n)
    ]


@pytest.fixture
def mock_fast_recall() -> AsyncMock:
    svc = AsyncMock()
    svc.is_fast_path_candidate = AsyncMock(return_value=False)
    svc.fast_recall = AsyncMock(return_value=[])
    return svc


@pytest.fixture
def router(mock_fast_recall, mock_config) -> RouterService:
    return RouterService(
        fast_recall_service=mock_fast_recall,
        config=mock_config,
    )


# ---------------------------------------------------------------------------
# route_request — simple vs complex
# ---------------------------------------------------------------------------

class TestRouteRequest:
    @pytest.mark.asyncio
    async def test_not_candidate_routes_to_standard(self, router, mock_fast_recall, ctx):
        mock_fast_recall.is_fast_path_candidate.return_value = False
        route, payload = await router.route_request("complex analysis query", ctx)
        assert route == "standard"
        assert payload is None

    @pytest.mark.asyncio
    async def test_fast_path_success(self, router, mock_fast_recall, ctx):
        blocks = _make_blocks(5, confidence=0.85, content_prefix="keyword")
        mock_fast_recall.is_fast_path_candidate.return_value = True
        mock_fast_recall.fast_recall.return_value = blocks

        route, payload = await router.route_request("what is keyword", ctx)
        assert route == "fast"
        assert payload is not None
        assert len(payload) == 5

    @pytest.mark.asyncio
    async def test_fast_path_quality_insufficient_fallback(self, router, mock_fast_recall, ctx):
        # Less than 3 results → quality check fails
        blocks = _make_blocks(2, confidence=0.5)
        mock_fast_recall.is_fast_path_candidate.return_value = True
        mock_fast_recall.fast_recall.return_value = blocks

        route, payload = await router.route_request("obscure query", ctx)
        assert route == "standard"
        assert payload is None

    @pytest.mark.asyncio
    async def test_fast_path_exception_fallback(self, router, mock_fast_recall, ctx):
        mock_fast_recall.is_fast_path_candidate.return_value = True
        mock_fast_recall.fast_recall.side_effect = FastPathError("boom")

        route, payload = await router.route_request("what is test", ctx)
        assert route == "standard"
        assert payload is None

    @pytest.mark.asyncio
    async def test_low_confidence_fallback(self, router, mock_fast_recall, ctx):
        # 5 blocks but avg confidence < 0.7
        blocks = _make_blocks(5, confidence=0.3, content_prefix="low")
        mock_fast_recall.is_fast_path_candidate.return_value = True
        mock_fast_recall.fast_recall.return_value = blocks

        route, payload = await router.route_request("low confidence test", ctx)
        assert route == "standard"


# ---------------------------------------------------------------------------
# should_use_fast_path
# ---------------------------------------------------------------------------

class TestShouldUseFastPath:
    @pytest.mark.asyncio
    async def test_should_use_fast_path_true(self, router, mock_fast_recall):
        blocks = _make_blocks(5, confidence=0.85, content_prefix="fast")
        mock_fast_recall.is_fast_path_candidate.return_value = True
        mock_fast_recall.fast_recall.return_value = blocks

        result = await router.should_use_fast_path(
            "what is fast", "t1/ws1/agent1", "agent1"
        )
        assert result is True

    @pytest.mark.asyncio
    async def test_should_use_fast_path_false(self, router, mock_fast_recall):
        mock_fast_recall.is_fast_path_candidate.return_value = False

        result = await router.should_use_fast_path(
            "complex reasoning", "t1/ws1/agent1", "agent1"
        )
        assert result is False

    @pytest.mark.asyncio
    async def test_should_use_fast_path_invalid_namespace(self, router, mock_fast_recall):
        # Bad namespace format (less than 3 parts) → returns False
        result = await router.should_use_fast_path("query", "bad-ns", "agent1")
        assert result is False


# ---------------------------------------------------------------------------
# Stats tracking
# ---------------------------------------------------------------------------

class TestRouterStats:
    @pytest.mark.asyncio
    async def test_stats_track_standard_path(self, router, mock_fast_recall, ctx):
        mock_fast_recall.is_fast_path_candidate.return_value = False
        await router.route_request("q1", ctx)

        stats = router.get_stats()
        assert stats["total_requests"] == 1
        assert stats["standard_path"] == 1

    @pytest.mark.asyncio
    async def test_stats_track_fast_path(self, router, mock_fast_recall, ctx):
        blocks = _make_blocks(5, confidence=0.85, content_prefix="stat")
        mock_fast_recall.is_fast_path_candidate.return_value = True
        mock_fast_recall.fast_recall.return_value = blocks

        await router.route_request("stat query keyword", ctx)
        stats = router.get_stats()
        assert stats["total_requests"] == 1
        assert stats["fast_path_attempts"] == 1
        assert stats["fast_path_success"] == 1
        assert stats["fast_path_success_rate"] == 1.0


# ---------------------------------------------------------------------------
# RequestClassifier
# ---------------------------------------------------------------------------

class TestRequestClassifier:
    def test_classify_simple_query(self):
        rtype, confidence = RequestClassifier.classify_request("what is the status")
        assert confidence >= 0.9

    def test_classify_complex_query(self):
        rtype, confidence = RequestClassifier.classify_request("why did this happen")
        assert confidence >= 0.7

    def test_estimate_complexity_short_query(self):
        score = RequestClassifier.estimate_complexity("hi")
        assert score < 0.5

    def test_estimate_complexity_long_query(self):
        long_q = "explain how to implement this, and why it matters, and the difference between approaches"
        score = RequestClassifier.estimate_complexity(long_q)
        assert score > 0.3
