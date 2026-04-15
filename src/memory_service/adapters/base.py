"""
LLM 适配器基础抽象

定义所有 LLM 适配器的接口
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional, AsyncIterator
from dataclasses import dataclass
import logging


logger = logging.getLogger(__name__)


@dataclass
class LLMResponse:
    """LLM 响应"""
    content: str
    model: str
    tokens_used: int = 0
    finish_reason: str = "stop"
    latency_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "content": self.content,
            "model": self.model,
            "tokens_used": self.tokens_used,
            "finish_reason": self.finish_reason,
            "latency_ms": self.latency_ms,
        }


@dataclass
class LLMStreamChunk:
    """LLM 流式响应块"""
    content: str
    delta: str
    finish_reason: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "content": self.content,
            "delta": self.delta,
            "finish_reason": self.finish_reason,
        }


class BaseLLMAdapter(ABC):
    """
    LLM 适配器基类

    提供统一的 LLM 调用接口,支持多种提供商
    """

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.model = config.get("model", "gpt-3.5-turbo")
        self.temperature = config.get("temperature", 0.7)
        self.max_tokens = config.get("max_tokens", 2000)
        self.timeout = config.get("timeout", 30)
        self.max_retries = config.get("max_retries", 3)
        self.retry_delay = config.get("retry_delay", 1.0)

    @abstractmethod
    async def generate(
        self,
        messages: List[Dict[str, str]],
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        **kwargs
    ) -> LLMResponse:
        """
        生成文本

        Args:
            messages: 消息列表
            temperature: 温度参数
            max_tokens: 最大token数
            **kwargs: 其他参数

        Returns:
            LLMResponse: 响应对象
        """
        pass

    @abstractmethod
    async def generate_stream(
        self,
        messages: List[Dict[str, str]],
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        **kwargs
    ) -> AsyncIterator[LLMStreamChunk]:
        """
        流式生成文本

        Args:
            messages: 消息列表
            temperature: 温度参数
            max_tokens: 最大token数
            **kwargs: 其他参数

        Yields:
            LLMStreamChunk: 流式响应块
        """
        pass

    @abstractmethod
    async def generate_structured(
        self,
        messages: List[Dict[str, str]],
        schema: Dict[str, Any],
        temperature: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        生成结构化输出

        Args:
            messages: 消息列表
            schema: 输出schema (JSON Schema)
            temperature: 温度参数
            **kwargs: 其他参数

        Returns:
            Dict: 结构化输出
        """
        pass

    async def health_check(self) -> bool:
        """
        健康检查

        Returns:
            bool: 是否健康
        """
        try:
            response = await self.generate(
                messages=[{"role": "user", "content": "ping"}],
                max_tokens=5,
            )
            return bool(response.content)
        except Exception as e:
            logger.warning(f"LLM health check failed: {e}")
            return False

    def count_tokens(self, text: str) -> int:
        """
        估算token数量(粗略估算)

        Args:
            text: 文本

        Returns:
            int: 估算的token数
        """
        # 粗略估算: 1 token ≈ 4 characters (英文) 或 1.5 characters (中文)
        chinese_chars = sum(1 for c in text if '\u4e00' <= c <= '\u9fff')
        other_chars = len(text) - chinese_chars
        return int(chinese_chars / 1.5 + other_chars / 4)

    def estimate_cost(self, tokens: int) -> float:
        """
        估算成本(美元)

        Args:
            tokens: token数量

        Returns:
            float: 估算成本
        """
        # 默认价格 (需要根据实际模型调整)
        input_price = 0.0015 / 1000  # per 1k tokens
        output_price = 0.002 / 1000
        return tokens * input_price

    async def close(self) -> None:
        """关闭适配器"""
        pass


class BaseEmbeddingAdapter(ABC):
    """
    Embedding 适配器基类
    """

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.model = config.get("model", "text-embedding-ada-002")
        self.dimension = config.get("dimension", 1536)
        self.batch_size = config.get("batch_size", 100)

    @abstractmethod
    async def embed_text(self, text: str) -> List[float]:
        """
        生成文本向量

        Args:
            text: 文本

        Returns:
            List[float]: 向量
        """
        pass

    @abstractmethod
    async def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """
        批量生成向量

        Args:
            texts: 文本列表

        Returns:
            List[List[float]]: 向量列表
        """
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
    """
    Reranker 适配器基类
    """

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.model = config.get("model", "default")
        self.top_k = config.get("top_k", 10)

    @abstractmethod
    async def rerank(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_k: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        重排序文档

        Args:
            query: 查询文本
            documents: 文档列表
            top_k: 返回top-k

        Returns:
            List[Dict]: 重排序后的文档
        """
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
