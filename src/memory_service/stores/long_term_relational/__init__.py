"""
长期关系存储 - PostgreSQL 实现

存储结构化事实和关系
"""

from memory_service.stores.long_term_relational.postgres_fact_store import (
    PostgresFactStore,
    Fact,
)

__all__ = [
    "PostgresFactStore",
    "Fact",
]
