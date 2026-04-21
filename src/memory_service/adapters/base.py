"""
适配器基础抽象

NLP 内核版本 - 移除 LLM 相关
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
import logging


logger = logging.getLogger(__name__)


class BaseEmbeddingAdapter(ABC):
    """Embedding 适配器基类"""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.model = config.get("model", "mxbai-embed-large")
        self.dimension = config.get("dimension", 1024)
        self.batch_size = config.get("batch_size", 32)

    @abstractmethod
    async def embed_text(self, text: str) -> List[float]:
        """生成文本向量"""
        pass

    @abstractmethod
    async def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """批量生成向量"""
        pass

    async def health_check(self) -> bool:
        """健康检查"""
        try:
            vector = await self.embed_text("test")
            return len(vector) == self.dimension
        except Exception as e:
            logger.warning(f"Embedding health check failed: {e}")
            return False

    async def close(self) -> None:
        """关闭适配器"""
        pass


class BaseRerankerAdapter(ABC):
    """Reranker 适配器基类"""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.model = config.get("model", "nomic-embed-text")
        self.top_k = config.get("top_k", 10)

    @abstractmethod
    async def rerank(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_k: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """重排序文档"""
        pass

    async def health_check(self) -> bool:
        """健康检查"""
        try:
            result = await self.rerank(
                query="test",
                documents=[{"id": "1", "text": "test"}],
                top_k=1,
            )
            return len(result) > 0
        except Exception as e:
            logger.warning(f"Reranker health check failed: {e}")
            return False

    async def close(self) -> None:
        """关闭适配器"""
        pass
