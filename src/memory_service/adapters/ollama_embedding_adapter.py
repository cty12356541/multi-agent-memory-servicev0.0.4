"""
Ollama Embedding 适配器
"""

import logging
from typing import List, Dict, Any

from memory_service.adapters.base import BaseEmbeddingAdapter
from memory_service.core.exceptions import BackendUnavailableError


logger = logging.getLogger(__name__)


class OllamaEmbeddingAdapter(BaseEmbeddingAdapter):
    """Ollama 本地向量模型 (nomic-embed-text, etc.)"""

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)

        self.base_url = config.get("base_url", "http://localhost:11434")
        self.timeout = float(config.get("timeout_seconds", 120.0))
        self._client = None

    async def _get_client(self):
        if self._client is None:
            try:
                import httpx
                self._client = httpx.AsyncClient(
                    base_url=self.base_url,
                    timeout=self.timeout,
                    trust_env=False,  # avoid proxying localhost Ollama
                )
                logger.info(f"Created Ollama embedding client: {self.model}")
            except Exception as e:
                raise BackendUnavailableError(f"Ollama client creation failed: {e}")
        return self._client

    async def embed_text(self, text: str) -> List[float]:
        try:
            client = await self._get_client()
            response = await client.post("/api/embeddings", json={
                "model": self.model,
                "prompt": text,
            })
            response.raise_for_status()
            data = response.json()
            return data.get("embedding", [])
        except Exception as e:
            logger.error(f"Ollama embed_text error: {e}")
            raise BackendUnavailableError(f"Ollama embedding failed: {e}")

    async def embed_batch(self, texts: List[str]) -> List[List[float]]:
        # 批量处理
        import asyncio
        tasks = [self.embed_text(text) for text in texts]
        return await asyncio.gather(*tasks)

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None
