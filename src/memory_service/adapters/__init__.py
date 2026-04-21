"""
适配器层

NLP 内核版本 - 仅保留 Embedding 和 Reranker
"""

from memory_service.adapters.base import (
    BaseEmbeddingAdapter,
    BaseRerankerAdapter,
)

__all__ = [
    "BaseEmbeddingAdapter",
    "BaseRerankerAdapter",
]
