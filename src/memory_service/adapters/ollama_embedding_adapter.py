"""
Ollama Embedding 适配器 — with LRU cache and Ollama native batch API
"""

import hashlib
import logging
import time
import asyncio
from collections import OrderedDict
from typing import List, Dict, Any, Optional

from memory_service.adapters.base import BaseEmbeddingAdapter
from memory_service.core.exceptions import BackendUnavailableError


logger = logging.getLogger(__name__)


class _EmbeddingCache:
    """Thread-safe LRU cache for embedding vectors.

    Key design:
    - Cache key = SHA256(normalized_text)[:16] for memory efficiency
    - Normalization: strip + lowercase to maximize hit rate
    - TTL: entries expire after `ttl_seconds` (default 3600 = 1h)
    - LRU eviction when `max_size` is reached (default 2048)
    """

    def __init__(self, max_size: int = 2048, ttl_seconds: int = 3600):
        self._cache: OrderedDict[str, tuple[List[float], float]] = OrderedDict()
        self._max_size = max_size
        self._ttl = ttl_seconds
        self._hits = 0
        self._misses = 0

    @staticmethod
    def _make_key(text: str) -> str:
        normalized = text.strip().lower()
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]

    def get(self, text: str) -> Optional[List[float]]:
        key = self._make_key(text)
        entry = self._cache.get(key)
        if entry is None:
            self._misses += 1
            return None
        vector, ts = entry
        if time.monotonic() - ts > self._ttl:
            del self._cache[key]
            self._misses += 1
            return None
        self._cache.move_to_end(key)
        self._hits += 1
        return vector

    def put(self, text: str, vector: List[float]) -> None:
        key = self._make_key(text)
        self._cache[key] = (vector, time.monotonic())
        self._cache.move_to_end(key)
        while len(self._cache) > self._max_size:
            self._cache.popitem(last=False)

    @property
    def stats(self) -> Dict[str, Any]:
        total = self._hits + self._misses
        hit_rate = self._hits / total if total > 0 else 0.0
        return {
            "size": len(self._cache),
            "max_size": self._max_size,
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate": f"{hit_rate:.1%}",
        }


class OllamaEmbeddingAdapter(BaseEmbeddingAdapter):
    """Ollama local embedding model with LRU cache and native batch API."""

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)

        self.base_url = config.get("base_url", "http://localhost:11434")
        self.timeout = float(config.get("timeout_seconds", 120.0))
        self._client = None
        self._client_loop_id: Optional[int] = None

        # Cache configuration
        cache_enabled = config.get("cache_enabled", True)
        cache_size = config.get("cache_max_size", 2048)
        cache_ttl = config.get("cache_ttl_seconds", 3600)
        self._cache = _EmbeddingCache(max_size=cache_size, ttl_seconds=cache_ttl) if cache_enabled else None

        if self._cache:
            logger.info(f"Embedding cache enabled: max_size={cache_size}, ttl={cache_ttl}s")

    async def _get_client(self):
        current_loop = asyncio.get_running_loop()
        current_loop_id = id(current_loop)

        # httpx AsyncClient is event-loop bound. Recreate if loop changed.
        if self._client is not None and self._client_loop_id != current_loop_id:
            try:
                await self._client.aclose()
            except Exception:
                pass
            finally:
                self._client = None
                self._client_loop_id = None

        if self._client is None:
            try:
                import httpx
                self._client = httpx.AsyncClient(
                    base_url=self.base_url,
                    timeout=self.timeout,
                    trust_env=False,
                )
                self._client_loop_id = current_loop_id
                logger.info(f"Created Ollama embedding client: {self.model}")
            except Exception as e:
                raise BackendUnavailableError(f"Ollama client creation failed: {e}")
        return self._client

    async def embed_text(self, text: str) -> List[float]:
        # Check cache first
        if self._cache:
            cached = self._cache.get(text)
            if cached is not None:
                return cached

        try:
            client = await self._get_client()
            # Use /api/embed (Ollama 0.20+) which supports batch input natively
            response = await client.post("/api/embed", json={
                "model": self.model,
                "input": text,
            })
            response.raise_for_status()
            data = response.json()
            embeddings = data.get("embeddings", [])
            vector = embeddings[0] if embeddings else data.get("embedding", [])

            # Store in cache
            if self._cache and vector:
                self._cache.put(text, vector)

            return vector
        except Exception as e:
            logger.error(f"Ollama embed_text error: {e}")
            raise BackendUnavailableError(f"Ollama embedding failed: {e}")

    async def embed_batch(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []

        # Separate cached vs uncached
        results: List[Optional[List[float]]] = [None] * len(texts)
        uncached_indices: List[int] = []
        uncached_texts: List[str] = []

        if self._cache:
            for i, text in enumerate(texts):
                cached = self._cache.get(text)
                if cached is not None:
                    results[i] = cached
                else:
                    uncached_indices.append(i)
                    uncached_texts.append(text)
        else:
            uncached_indices = list(range(len(texts)))
            uncached_texts = list(texts)

        if not uncached_texts:
            return results  # type: ignore

        # Batch call for uncached texts
        try:
            client = await self._get_client()
            response = await client.post("/api/embed", json={
                "model": self.model,
                "input": uncached_texts,
            })
            response.raise_for_status()
            data = response.json()
            batch_embeddings = data.get("embeddings", [])

            for j, idx in enumerate(uncached_indices):
                if j < len(batch_embeddings):
                    vec = batch_embeddings[j]
                    results[idx] = vec
                    if self._cache and vec:
                        self._cache.put(uncached_texts[j], vec)

            # Fill any remaining None with empty
            return [r if r is not None else [] for r in results]

        except Exception as e:
            # Fallback: try one-by-one for uncached
            logger.warning(f"Batch embed failed, falling back to serial: {e}")
            for j, idx in enumerate(uncached_indices):
                try:
                    vec = await self.embed_text(uncached_texts[j])
                    results[idx] = vec
                except Exception:
                    results[idx] = []
            return [r if r is not None else [] for r in results]

    @property
    def cache_stats(self) -> Dict[str, Any]:
        """Return cache statistics for monitoring."""
        if self._cache:
            return self._cache.stats
        return {"cache_enabled": False}

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None
            self._client_loop_id = None
