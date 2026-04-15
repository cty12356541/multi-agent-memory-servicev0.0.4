"""
存储层管理器 - Store Manager

统一管理所有存储层连接，提供：
- 全局单例模式
- 连接池复用
- 懒加载初始化
- 健康检查聚合
"""

import logging
from typing import Any, Dict, Optional, List
from dataclasses import dataclass, field

from ..core.config import get_config
from .base import HealthCheckResult
from .short_term.redis_store import RedisStore
from .mid_term.postgres_log_store import PostgresMidTermLogStore
from .long_term_vector.qdrant_store import QdrantVectorStore
from .long_term_relational.postgres_fact_store import PostgresFactStore
from .long_term_graph.neo4j_store import Neo4jGraphStore


logger = logging.getLogger(__name__)


@dataclass
class StoreManagerConfig:
    """存储管理器配置"""
    redis_reuse_connection: bool = True
    postgres_reuse_connection: bool = True
    qdrant_reuse_connection: bool = True
    neo4j_reuse_connection: bool = True
    lazy_init: bool = True  # 懒加载


class StoreManager:
    """
    全局存储管理器
    
    提供所有存储层的单例访问，避免重复创建连接
    """
    
    _instance: Optional["StoreManager"] = None
    _initialized: bool = False
    
    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self, config: Optional[StoreManagerConfig] = None):
        if self._initialized:
            return
        
        self._config = config or StoreManagerConfig()
        self._stores: Dict[str, Any] = {}
        self._init_order: List[str] = []  # 初始化顺序，用于调试
        self._initialized = True
        
        logger.info("StoreManager initialized")
    
    @classmethod
    def get_instance(cls, config: Optional[StoreManagerConfig] = None) -> "StoreManager":
        """获取单例实例"""
        if cls._instance is None:
            cls._instance = cls(config)
        return cls._instance
    
    @classmethod
    def reset(cls) -> None:
        """重置单例（用于测试）"""
        if cls._instance is not None:
            # 关闭所有连接
            for name in list(cls._instance._stores.keys()):
                store = cls._instance._stores.get(name)
                if store and hasattr(store, 'close'):
                    import asyncio
                    try:
                        asyncio.get_event_loop().run_until_complete(store.close())
                    except Exception as e:
                        logger.warning(f"Failed to close {name}: {e}")
            cls._instance._stores.clear()
        cls._instance = None
    
    @property
    def redis(self) -> RedisStore:
        """获取 Redis 存储单例"""
        if "redis" not in self._stores:
            logger.info("Creating RedisStore singleton")
            from ..core.config import get_config
            config = get_config()
            self._stores["redis"] = RedisStore(config.redis.__dict__)
            self._init_order.append("redis")
        return self._stores["redis"]
    
    @property
    def postgres_mid_term(self) -> PostgresMidTermLogStore:
        """获取中期日志存储单例"""
        if "postgres_mid" not in self._stores:
            logger.info("Creating PostgresMidTermLogStore singleton")
            from ..core.config import get_config
            config = get_config()
            self._stores["postgres_mid"] = PostgresMidTermLogStore(config.postgres.__dict__)
            self._init_order.append("postgres_mid")
        return self._stores["postgres_mid"]
    
    @property
    def postgres_fact(self) -> PostgresFactStore:
        """获取长期关系存储单例"""
        if "postgres_fact" not in self._stores:
            logger.info("Creating PostgresFactStore singleton")
            from ..core.config import get_config
            config = get_config()
            self._stores["postgres_fact"] = PostgresFactStore(config.postgres.__dict__)
            self._init_order.append("postgres_fact")
        return self._stores["postgres_fact"]
    
    @property
    def qdrant(self) -> QdrantVectorStore:
        """获取向量存储单例"""
        if "qdrant" not in self._stores:
            logger.info("Creating QdrantVectorStore singleton")
            from ..core.config import get_config
            config = get_config()
            self._stores["qdrant"] = QdrantVectorStore(config.qdrant.__dict__)
            self._init_order.append("qdrant")
        return self._stores["qdrant"]
    
    @property
    def neo4j(self) -> Neo4jGraphStore:
        """获取图谱存储单例"""
        if "neo4j" not in self._stores:
            logger.info("Creating Neo4jGraphStore singleton")
            from ..core.config import get_config
            config = get_config()
            self._stores["neo4j"] = Neo4jGraphStore(config.neo4j.__dict__)
            self._init_order.append("neo4j")
        return self._stores["neo4j"]
    
    def get_store(self, name: str) -> Any:
        """根据名称获取存储"""
        return self._stores.get(name)
    
    async def health_check_all(self) -> Dict[str, HealthCheckResult]:
        """执行所有存储的健康检查"""
        results = {}
        
        for name, store in self._stores.items():
            try:
                if hasattr(store, 'health_check'):
                    result = await store.health_check()
                    results[name] = result
            except Exception as e:
                logger.warning(f"Health check failed for {name}: {e}")
                results[name] = HealthCheckResult(
                    healthy=False,
                    latency_ms=0,
                    message=f"Health check error: {str(e)}"
                )
        
        return results
    
    async def close_all(self) -> None:
        """关闭所有存储连接"""
        for name, store in self._stores.items():
            try:
                if hasattr(store, 'close'):
                    await store.close()
                    logger.info(f"Closed {name}")
            except Exception as e:
                logger.warning(f"Failed to close {name}: {e}")
        
        self._stores.clear()
    
    def get_stats(self) -> Dict[str, Any]:
        """获取管理器统计信息"""
        return {
            "initialized": self._initialized,
            "stores_loaded": list(self._stores.keys()),
            "init_order": self._init_order,
            "config": {
                "lazy_init": self._config.lazy_init,
                "redis_reuse": self._config.redis_reuse_connection,
            }
        }


def get_store_manager() -> StoreManager:
    """获取全局存储管理器"""
    return StoreManager.get_instance()