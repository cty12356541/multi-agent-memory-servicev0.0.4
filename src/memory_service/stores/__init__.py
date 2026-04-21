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


_instances = {}


def _get_config_dict():
    try:
        from memory_service.core.config import get_config
        from dataclasses import asdict
        config = get_config()
        return {
            "redis": asdict(config.redis) if config.redis else None,
            "postgres": asdict(config.postgres) if config.postgres else None,
            "qdrant": asdict(config.qdrant) if config.qdrant else None,
            "neo4j": asdict(config.neo4j) if config.neo4j else None,
        }
    except Exception:
        return {"redis": None, "postgres": None, "qdrant": None, "neo4j": None}


def get_redis_store():
    if "redis" not in _instances:
        conf = _get_config_dict()
        if conf["redis"]:
            _instances["redis"] = RedisShortTermStore(conf["redis"])
    return _instances.get("redis")


def get_postgres_log_store():
    if "pg_log" not in _instances:
        conf = _get_config_dict()
        if conf["postgres"]:
            _instances["pg_log"] = PostgresMidTermLogStore(conf["postgres"])
    return _instances.get("pg_log")


def get_postgres_fact_store():
    if "pg_fact" not in _instances:
        conf = _get_config_dict()
        if conf["postgres"]:
            _instances["pg_fact"] = PostgresFactStore(conf["postgres"])
    return _instances.get("pg_fact")


def get_qdrant_store():
    if "qdrant" not in _instances:
        conf = _get_config_dict()
        if conf["qdrant"]:
            _instances["qdrant"] = QdrantVectorStore(conf["qdrant"])
    return _instances.get("qdrant")


def get_neo4j_store():
    if "neo4j" not in _instances:
        conf = _get_config_dict()
        if conf["neo4j"]:
            _instances["neo4j"] = Neo4jGraphStore(conf["neo4j"])
    return _instances.get("neo4j")


def close_all_stores():
    _instances.clear()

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
