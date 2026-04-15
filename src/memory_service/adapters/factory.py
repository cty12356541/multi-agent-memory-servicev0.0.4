"""
适配器工厂

统一管理所有适配器的创建和配置
"""

import logging
from typing import Dict, Any, Optional

from memory_service.adapters.base import (
    BaseLLMAdapter,
    BaseEmbeddingAdapter,
    BaseRerankerAdapter,
)
from memory_service.adapters.openai_adapter import OpenAILLMAdapter
from memory_service.adapters.ollama_adapter import OllamaLLMAdapter


logger = logging.getLogger(__name__)


class AdapterFactory:
    """
    适配器工厂

    根据配置创建相应的适配器实例
    """

    # 注册的适配器类
    _llm_adapters = {
        "openai": OpenAILLMAdapter,
        "ollama": OllamaLLMAdapter,
    }

    @classmethod
    def register_llm_adapter(cls, name: str, adapter_class: type) -> None:
        """
        注册 LLM 适配器

        Args:
            name: 适配器名称
            adapter_class: 适配器类
        """
        cls._llm_adapters[name] = adapter_class
        logger.info(f"Registered LLM adapter: {name}")

    @classmethod
    def create_llm_adapter(cls, config: Dict[str, Any]) -> BaseLLMAdapter:
        """
        创建 LLM 适配器

        Args:
            config: 适配器配置
                {
                    "provider": "openai" | "ollama" | ...,
                    "model": "...",
                    "temperature": 0.7,
                    "max_tokens": 2000,
                    ...
                }

        Returns:
            BaseLLMAdapter: LLM 适配器实例

        Raises:
            ValueError: 不支持的 provider
        """
        provider = config.get("provider", "openai")

        if provider not in cls._llm_adapters:
            raise ValueError(
                f"Unsupported LLM provider: {provider}. "
                f"Supported providers: {list(cls._llm_adapters.keys())}"
            )

        adapter_class = cls._llm_adapters[provider]
        adapter = adapter_class(config)

        logger.info(f"Created LLM adapter: provider={provider}, model={config.get('model')}")

        return adapter

    @classmethod
    def create_embedding_adapter(cls, config: Dict[str, Any]) -> BaseEmbeddingAdapter:
        """
        创建 Embedding 适配器

        Args:
            config: 适配器配置
                {
                    "provider": "openai" | "ollama",
                    "model": "...",
                    "dimension": 1536,
                    ...
                }

        Returns:
            BaseEmbeddingAdapter: Embedding 适配器实例
        """
        provider = config.get("provider", "openai")

        if provider == "openai":
            from memory_service.adapters.openai_embedding_adapter import OpenAIEmbeddingAdapter
            adapter_class = OpenAIEmbeddingAdapter
        elif provider == "ollama":
            from memory_service.adapters.ollama_embedding_adapter import OllamaEmbeddingAdapter
            adapter_class = OllamaEmbeddingAdapter
        else:
            raise ValueError(f"Unsupported embedding provider: {provider}")

        adapter = adapter_class(config)
        logger.info(f"Created embedding adapter: provider={provider}, model={config.get('model')}")

        return adapter

    @classmethod
    def create_reranker_adapter(cls, config: Dict[str, Any]) -> BaseRerankerAdapter:
        """
        创建 Reranker 适配器

        Args:
            config: 适配器配置
                {
                    "provider": "cohere" | "ollama",
                    "model": "...",
                    ...
                }

        Returns:
            BaseRerankerAdapter: Reranker 适配器实例
        """
        provider = config.get("provider", "cohere")

        if provider == "cohere":
            from memory_service.adapters.cohere_rerank_adapter import CohereRerankerAdapter
            adapter_class = CohereRerankerAdapter
        elif provider == "ollama":
            from memory_service.adapters.ollama_rerank_adapter import OllamaRerankerAdapter
            adapter_class = OllamaRerankerAdapter
        else:
            raise ValueError(f"Unsupported reranker provider: {provider}")

        adapter = adapter_class(config)
        logger.info(f"Created reranker adapter: provider={provider}, model={config.get('model')}")

        return adapter

    @classmethod
    async def create_all_adapters(cls, config: Dict[str, Any]) -> Dict[str, Any]:
        """
        创建所有适配器

        Args:
            config: 总配置
                {
                    "llm": {...},
                    "embedding": {...},
                    "reranker": {...},
                }

        Returns:
            Dict: 适配器字典
                {
                    "llm": BaseLLMAdapter,
                    "embedding": BaseEmbeddingAdapter,
                    "reranker": BaseRerankerAdapter,
                }
        """
        adapters = {}

        # LLM 适配器
        if "llm" in config:
            adapters["llm"] = cls.create_llm_adapter(config["llm"])

        # Embedding 适配器
        if "embedding" in config:
            adapters["embedding"] = cls.create_embedding_adapter(config["embedding"])

        # Reranker 适配器
        if "reranker" in config:
            adapters["reranker"] = cls.create_reranker_adapter(config["reranker"])

        logger.info(f"Created all adapters: {list(adapters.keys())}")

        return adapters

    @classmethod
    async def health_check_all(cls, adapters: Dict[str, Any]) -> Dict[str, bool]:
        """
        检查所有适配器健康状态

        Args:
            adapters: 适配器字典

        Returns:
            Dict[str, bool]: 健康状态
        """
        health_status = {}

        for name, adapter in adapters.items():
            try:
                healthy = await adapter.health_check()
                health_status[name] = healthy
                logger.info(f"Adapter {name} health: {'OK' if healthy else 'FAILED'}")
            except Exception as e:
                health_status[name] = False
                logger.error(f"Adapter {name} health check failed: {e}")

        return health_status

    @classmethod
    async def close_all(cls, adapters: Dict[str, Any]) -> None:
        """
        关闭所有适配器

        Args:
            adapters: 适配器字典
        """
        for name, adapter in adapters.items():
            try:
                await adapter.close()
                logger.info(f"Closed adapter: {name}")
            except Exception as e:
                logger.error(f"Error closing adapter {name}: {e}")


__all__ = ["AdapterFactory"]
