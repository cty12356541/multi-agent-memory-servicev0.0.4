"""
适配器层

统一管理所有外部服务适配器
"""

from memory_service.adapters.base import (
    BaseLLMAdapter,
    BaseEmbeddingAdapter,
    BaseRerankerAdapter,
    LLMResponse,
    LLMStreamChunk,
)
from memory_service.adapters.openai_adapter import OpenAILLMAdapter
from memory_service.adapters.ollama_adapter import OllamaLLMAdapter
from memory_service.adapters.factory import AdapterFactory

__all__ = [
    # Base
    "BaseLLMAdapter",
    "BaseEmbeddingAdapter",
    "BaseRerankerAdapter",
    "LLMResponse",
    "LLMStreamChunk",
    # Implementations
    "OpenAILLMAdapter",
    "OllamaLLMAdapter",
    # Factory
    "AdapterFactory",
]
