"""
存储层 - 多层记忆存储实现

提供三层记忆架构:
- L1 短期记忆: Redis (TTL 3600s)
- L2 中期日志: PostgreSQL 事件日志
- L3 长期知识: 向量(Qdrant) + 关系(PostgreSQL) + 图(Neo4j)
"""

from memory_service.stores.base import (
    BaseStore,
    BaseVectorStore,
    BaseRelationalStore,
    BaseGraphStore,
    HealthCheckResult,
    StoreMetrics,
)

from memory_service.stores.short_term.redis_store import RedisShortTermStore
from memory_service.stores.mid_term.postgres_log_store import (
    PostgresMidTermLogStore,
    MidTermLogEvent,
)
from memory_service.stores.long_term_vector.qdrant_store import QdrantVectorStore
from memory_service.stores.long_term_relational.postgres_fact_store import (
    PostgresFactStore,
    Fact,
)
from memory_service.stores.long_term_graph.neo4j_store import Neo4jGraphStore

__all__ = [
    # Base abstractions
    "BaseStore",
    "BaseVectorStore",
    "BaseRelationalStore",
    "BaseGraphStore",
    "HealthCheckResult",
    "StoreMetrics",
    # Short-term stores
    "RedisShortTermStore",
    # Mid-term stores
    "PostgresMidTermLogStore",
    "MidTermLogEvent",
    # Long-term vector stores
    "QdrantVectorStore",
    # Long-term relational stores
    "PostgresFactStore",
    "Fact",
    # Long-term graph stores
    "Neo4jGraphStore",
]
