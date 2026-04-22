"""
Unit tests for memory_service.adapters

Covers:
- BaseEmbeddingAdapter / BaseRerankerAdapter: abstract interface, health_check failure
- OllamaEmbeddingAdapter: embed_text (mocked httpx), embed_batch, close
- OllamaRerankerAdapter: bi_encoder rerank (mocked httpx), cosine_similarity, _parse_score,
  _effective_mode, cross_encoder path
"""

from __future__ import annotations

import asyncio
import math
from typing import Any, Dict, List
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from memory_service.adapters.base import BaseEmbeddingAdapter, BaseRerankerAdapter
from memory_service.adapters.ollama_embedding_adapter import OllamaEmbeddingAdapter
from memory_service.adapters.ollama_rerank_adapter import OllamaRerankerAdapter
from memory_service.core.exceptions import BackendUnavailableError


# ---------------------------------------------------------------------------
# Concrete stubs for testing ABCs
# ---------------------------------------------------------------------------


class _StubEmbeddingAdapter(BaseEmbeddingAdapter):
    async def embed_text(self, text: str) -> List[float]:
        return [0.1] * self.dimension

    async def embed_batch(self, texts: List[str]) -> List[List[float]]:
        return [[0.1] * self.dimension for _ in texts]


class _StubRerankerAdapter(BaseRerankerAdapter):
    async def rerank(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_k: int | None = None,
    ) -> List[Dict[str, Any]]:
        return documents[: (top_k or self.top_k)]


# ==================== BaseEmbeddingAdapter ====================


class TestBaseEmbeddingAdapter:
    def test_config_defaults(self):
        adapter = _StubEmbeddingAdapter({})
        assert adapter.model == "mxbai-embed-large"
        assert adapter.dimension == 1024
        assert adapter.batch_size == 32

    def test_custom_config(self):
        adapter = _StubEmbeddingAdapter({"model": "custom-model", "dimension": 512})
        assert adapter.model == "custom-model"
        assert adapter.dimension == 512

    @pytest.mark.asyncio
    async def test_health_check_success(self):
        adapter = _StubEmbeddingAdapter({"dimension": 3})
        result = await adapter.health_check()
        assert result is True

    @pytest.mark.asyncio
    async def test_health_check_failure(self):
        """health_check catches exception and returns False."""

        class _Fail(BaseEmbeddingAdapter):
            async def embed_text(self, text): raise RuntimeError("fail")
            async def embed_batch(self, texts): return []

        adapter = _Fail({"dimension": 3})
        assert await adapter.health_check() is False

    @pytest.mark.asyncio
    async def test_close_noop(self):
        adapter = _StubEmbeddingAdapter({})
        await adapter.close()  # should not raise


# ==================== BaseRerankerAdapter ====================


class TestBaseRerankerAdapter:
    def test_config_defaults(self):
        adapter = _StubRerankerAdapter({})
        assert adapter.model == "nomic-embed-text"
        assert adapter.top_k == 10

    @pytest.mark.asyncio
    async def test_health_check_success(self):
        adapter = _StubRerankerAdapter({})
        assert await adapter.health_check() is True

    @pytest.mark.asyncio
    async def test_close_noop(self):
        adapter = _StubRerankerAdapter({})
        await adapter.close()


# ==================== OllamaEmbeddingAdapter ====================


class TestOllamaEmbeddingAdapter:
    def _make_adapter(self, **overrides):
        cfg = {"base_url": "http://localhost:11434", "model": "test-embed"}
        cfg.update(overrides)
        return OllamaEmbeddingAdapter(cfg)

    @pytest.mark.asyncio
    async def test_embed_text_mocked(self):
        adapter = self._make_adapter()
        mock_response = MagicMock()
        mock_response.json.return_value = {"embedding": [0.1, 0.2, 0.3]}
        mock_response.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=mock_response)

        adapter._client = mock_client  # bypass _get_client

        result = await adapter.embed_text("hello world")
        assert result == [0.1, 0.2, 0.3]
        mock_client.post.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_embed_text_error_raises(self):
        adapter = self._make_adapter()
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(side_effect=RuntimeError("connection failed"))
        adapter._client = mock_client

        with pytest.raises(BackendUnavailableError):
            await adapter.embed_text("fail")

    @pytest.mark.asyncio
    async def test_embed_batch_mocked(self):
        adapter = self._make_adapter()
        mock_response = MagicMock()
        mock_response.json.return_value = {"embedding": [0.5]}
        mock_response.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=mock_response)
        adapter._client = mock_client

        results = await adapter.embed_batch(["text1", "text2"])
        assert len(results) == 2
        assert results[0] == [0.5]

    @pytest.mark.asyncio
    async def test_close_closes_client(self):
        adapter = self._make_adapter()
        mock_client = AsyncMock()
        adapter._client = mock_client

        await adapter.close()
        mock_client.aclose.assert_awaited_once()
        assert adapter._client is None

    @pytest.mark.asyncio
    async def test_close_no_client(self):
        adapter = self._make_adapter()
        adapter._client = None
        await adapter.close()  # should not raise


# ==================== OllamaRerankerAdapter ====================


class TestOllamaRerankerAdapter:
    def _make_adapter(self, **overrides):
        cfg = {
            "base_url": "http://localhost:11434",
            "embedding_model": "test-embed",
            "rerank_mode": "bi_encoder",
        }
        cfg.update(overrides)
        return OllamaRerankerAdapter(cfg)

    def test_cosine_similarity_identical(self):
        adapter = self._make_adapter()
        vec = [1.0, 0.0, 0.0]
        assert adapter._cosine_similarity(vec, vec) == pytest.approx(1.0)

    def test_cosine_similarity_orthogonal(self):
        adapter = self._make_adapter()
        assert adapter._cosine_similarity([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)

    def test_cosine_similarity_zero_vector(self):
        adapter = self._make_adapter()
        assert adapter._cosine_similarity([0.0, 0.0], [1.0, 0.0]) == 0.0

    def test_parse_score_valid(self):
        adapter = self._make_adapter()
        assert adapter._parse_score("0.85") == pytest.approx(0.85)

    def test_parse_score_percentage(self):
        adapter = self._make_adapter()
        assert adapter._parse_score("85") == pytest.approx(0.85)

    def test_parse_score_invalid(self):
        adapter = self._make_adapter()
        assert adapter._parse_score("no score here") == 0.0

    def test_parse_score_empty(self):
        adapter = self._make_adapter()
        assert adapter._parse_score("") == 0.0

    def test_effective_mode_bi_encoder(self):
        adapter = self._make_adapter(rerank_mode="bi_encoder")
        assert adapter._effective_mode() == "bi_encoder"

    def test_effective_mode_auto_reranker(self):
        adapter = self._make_adapter(rerank_mode="auto", embedding_model="my-reranker-model")
        assert adapter._effective_mode() == "cross_encoder"

    def test_effective_mode_auto_non_reranker(self):
        adapter = self._make_adapter(rerank_mode="auto", embedding_model="nomic-embed-text")
        assert adapter._effective_mode() == "bi_encoder"

    @pytest.mark.asyncio
    async def test_rerank_bi_encoder_mocked(self):
        adapter = self._make_adapter()

        # Mock _embed to return fixed vectors
        async def fake_embed(text):
            if text == "query":
                return [1.0, 0.0, 0.0]
            return [0.9, 0.1, 0.0]

        adapter._embed = fake_embed
        adapter._client = AsyncMock()  # prevent real HTTP

        docs = [
            {"id": "1", "text": "doc1"},
            {"id": "2", "text": "doc2"},
        ]
        results = await adapter.rerank("query", docs, top_k=2)
        assert len(results) == 2
        assert "_rerank_score" in results[0]
        # Both should be sorted by score descending
        assert results[0]["_rerank_score"] >= results[1]["_rerank_score"]

    @pytest.mark.asyncio
    async def test_rerank_cross_encoder_mocked(self):
        adapter = self._make_adapter(rerank_mode="cross_encoder")

        # Mock _cross_encode_score
        async def fake_score(query, doc):
            return 0.9 if "relevant" in doc else 0.1

        adapter._cross_encode_score = fake_score
        adapter._client = AsyncMock()

        docs = [
            {"id": "1", "text": "relevant document"},
            {"id": "2", "text": "irrelevant"},
        ]
        results = await adapter.rerank("query", docs, top_k=1)
        assert len(results) == 1
        assert results[0]["id"] == "1"

    @pytest.mark.asyncio
    async def test_rerank_error_raises(self):
        adapter = self._make_adapter()
        adapter._embed = AsyncMock(side_effect=RuntimeError("boom"))
        adapter._client = AsyncMock()

        with pytest.raises(BackendUnavailableError):
            await adapter.rerank("query", [{"id": "1", "text": "doc"}])

    @pytest.mark.asyncio
    async def test_close_closes_client(self):
        adapter = self._make_adapter()
        mock_client = AsyncMock()
        adapter._client = mock_client

        await adapter.close()
        mock_client.aclose.assert_awaited_once()
        assert adapter._client is None
