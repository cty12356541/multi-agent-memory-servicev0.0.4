"""
OpenAI Embedding 适配器
"""

import logging
from typing import List, Dict, Any

from memory_service.adapters.base import BaseEmbeddingAdapter
from memory_service.core.exceptions import BackendUnavailableError


logger = logging.getLogger(__name__)


class OpenAIEmbeddingAdapter(BaseEmbeddingAdapter):
    """OpenAI text-embedding-ada-002"""

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)

        self.api_key = config.get("api_key")
        if not self.api_key:
            raise ValueError("OpenAI API key is required")

        self._client = None

    async def _get_client(self):
        if self._client is None:
            try:
                from openai import AsyncOpenAI
                self._client = AsyncOpenAI(api_key=self.api_key)
                logger.info(f"Created OpenAI embedding client: {self.model}")
            except Exception as e:
                raise BackendUnavailableError(f"OpenAI client creation failed: {e}")
        return self._client

    async def embed_text(self, text: str) -> List[float]:
        try:
            client = await self._get_client()
            response = await client.embeddings.create(
                model=self.model,
                input=text,
            )
            return response.data[0].embedding
        except Exception as e:
            logger.error(f"OpenAI embed_text error: {e}")
            raise BackendUnavailableError(f"OpenAI embedding failed: {e}")

    async def embed_batch(self, texts: List[str]) -> List[List[float]]:
        try:
            client = await self._get_client()
            response = await client.embeddings.create(
                model=self.model,
                input=texts,
            )
            return [item.embedding for item in response.data]
        except Exception as e:
            logger.error(f"OpenAI embed_batch error: {e}")
            raise BackendUnavailableError(f"OpenAI batch embedding failed: {e}")

    async def close(self) -> None:
        if self._client is not None:
            await self._client.close()
            self._client = None
