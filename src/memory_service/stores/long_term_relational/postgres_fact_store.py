"""
PostgreSQL 关系事实存储

实现长期记忆的关系型事实存储
"""

import logging
import time
import uuid
import json
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
import asyncio

from memory_service.stores.base import BaseRelationalStore, HealthCheckResult
from memory_service.core.exceptions import BackendUnavailableError


logger = logging.getLogger(__name__)


class Fact:
    """事实对象"""

    def __init__(
        self,
        fact_id: str,
        subject: str,
        predicate: str,
        object: str,
        namespace: str,
        agent_id: str,
        confidence: float = 1.0,
        source: str = "extracted",
        metadata: Optional[Dict[str, Any]] = None,
        created_at: Optional[datetime] = None,
        expires_at: Optional[datetime] = None,
    ):
        self.fact_id = fact_id
        self.subject = subject
        self.predicate = predicate
        self.object = object
        self.namespace = namespace
        self.agent_id = agent_id
        self.confidence = confidence
        self.source = source
        self.metadata = metadata or {}
        self.created_at = created_at or datetime.now(timezone.utc)
        self.expires_at = expires_at

    def to_dict(self) -> Dict[str, Any]:
        return {
            "fact_id": self.fact_id,
            "subject": self.subject,
            "predicate": self.predicate,
            "object": self.object,
            "namespace": self.namespace,
            "agent_id": self.agent_id,
            "confidence": self.confidence,
            "source": self.source,
            "metadata": self.metadata,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Fact":
        created_at = data.get("created_at")
        if isinstance(created_at, str):
            created_at = datetime.fromisoformat(created_at)

        expires_at = data.get("expires_at")
        if isinstance(expires_at, str):
            expires_at = datetime.fromisoformat(expires_at)

        return cls(
            fact_id=data["fact_id"],
            subject=data["subject"],
            predicate=data["predicate"],
            object=data["object"],
            namespace=data["namespace"],
            agent_id=data["agent_id"],
            confidence=data.get("confidence", 1.0),
            source=data.get("source", "extracted"),
            metadata=data.get("metadata", {}),
            created_at=created_at,
            expires_at=expires_at,
        )


class PostgresFactStore(BaseRelationalStore):
    """
    PostgreSQL 关系事实存储

    特性:
    - 连接池管理
    - 自动重连
    - 内存回退
    - 事实三元组存储(主语-谓语-宾语)
    - 置信度支持
    - 过期时间支持
    - 健康检查
    - 指标收集
    """

    # 类级别的共享连接池
    _shared_pool = None
    _shared_connected = False
    _shared_lock = asyncio.Lock()

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)

        # PostgreSQL 配置
        self.host = config.get("host", "localhost")
        self.port = config.get("port", 5432)
        self.database = config.get("database", "memory_service")
        self.user = config.get("user", "postgres")
        self.password = config.get("password", "postgres")
        self.min_size = config.get("pool_min_size", 1)
        self.max_size = config.get("pool_max_size", 10)
        self.command_timeout = config.get("command_timeout", 60)

        # 内部状态
        self._pool = None
        self._facts: Dict[str, Fact] = {}

    async def _ensure_connection(self) -> None:
        """确保 PostgreSQL 连接已建立"""
        if self._is_connected:
            return

        async with self._shared_lock:
            # 双重检查
            if self._is_connected:
                return

            try:
                import asyncpg

                # 如果共享连接池不存在或未连接,创建新连接
                if not PostgresFactStore._shared_connected or PostgresFactStore._shared_pool is None:
                    PostgresFactStore._shared_pool = await asyncpg.create_pool(
                        host=self.host,
                        port=self.port,
                        database=self.database,
                        user=self.user,
                        password=self.password,
                        min_size=self.min_size,
                        max_size=self.max_size,
                        command_timeout=self.command_timeout,
                    )

                    # 测试连接
                    async with PostgresFactStore._shared_pool.acquire() as conn:
                        await conn.fetchval("SELECT 1")

                    PostgresFactStore._shared_connected = True

                    logger.info(f"Created PostgreSQL fact store connection pool at {self.host}:{self.port}")

                self._pool = PostgresFactStore._shared_pool
                self._is_connected = True

            except Exception as e:
                logger.warning(f"PostgreSQL connection failed: {e}, using in-memory fallback")
                self._metrics.connection_errors += 1
                self._is_connected = False
                self._pool = None
                PostgresFactStore._shared_connected = False

    async def health_check(self) -> HealthCheckResult:
        """执行健康检查"""
        start_time = time.time()

        if not self._is_connected:
            try:
                await self._ensure_connection()
            except Exception as e:
                return HealthCheckResult(
                    healthy=False,
                    latency_ms=0,
                    message=f"Connection failed: {e}",
                    details={"fallback": "using in-memory"}
                )

        if self._pool is None:
            # 使用内存回退
            return HealthCheckResult(
                healthy=True,
                latency_ms=(time.time() - start_time) * 1000,
                message="Using in-memory fallback",
                details={"fact_count": len(self._facts)}
            )

        try:
            async with self._pool.acquire() as conn:
                await conn.fetchval("SELECT 1")

            latency_ms = (time.time() - start_time) * 1000

            return HealthCheckResult(
                healthy=True,
                latency_ms=latency_ms,
                message="OK",
                details={
                    "host": f"{self.host}:{self.port}",
                    "database": self.database,
                }
            )

        except Exception as e:
            return HealthCheckResult(
                healthy=False,
                latency_ms=(time.time() - start_time) * 1000,
                message=f"Health check failed: {e}",
                details={"fallback": "using in-memory"}
            )

    async def insert(self, table: str, data: Dict[str, Any]) -> str:
        """
        插入记录

        Args:
            table: 表名
            data: 记录数据

        Returns:
            str: 新记录的 ID
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            if table == "facts":
                # 插入事实
                fact = Fact.from_dict(data)

                if not fact.fact_id:
                    fact.fact_id = f"fact_{uuid.uuid4().hex[:12]}"

                if self._pool is not None:
                    async with self._pool.acquire() as conn:
                        await conn.execute(
                            """
                            INSERT INTO facts (
                                fact_id, subject, predicate, object,
                                namespace, agent_id, confidence, source,
                                metadata, created_at, expires_at
                            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
                            ON CONFLICT (fact_id) DO UPDATE SET
                                subject = EXCLUDED.subject,
                                predicate = EXCLUDED.predicate,
                                object = EXCLUDED.object,
                                confidence = EXCLUDED.confidence,
                                metadata = EXCLUDED.metadata,
                                expires_at = EXCLUDED.expires_at
                            """,
                            fact.fact_id,
                            fact.subject,
                            fact.predicate,
                            fact.object,
                            fact.namespace,
                            fact.agent_id,
                            fact.confidence,
                            fact.source,
                            json.dumps(fact.metadata, ensure_ascii=False),
                            fact.created_at,
                            fact.expires_at,
                        )

                    self._record_operation(True, (time.time() - start_time) * 1000)
                    return fact.fact_id

                # 内存回退
                self._facts[fact.fact_id] = fact
                self._record_operation(True, (time.time() - start_time) * 1000)
                return fact.fact_id

            else:
                raise ValueError(f"Unknown table: {table}")

        except Exception as e:
            logger.error(f"Error inserting to {table}: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to insert to PostgreSQL: {e}")

    async def query(
        self,
        table: str,
        filters: Dict[str, Any],
        limit: int = 100,
        offset: int = 0,
        order_by: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        查询记录

        Args:
            table: 表名
            filters: 过滤条件
            limit: 返回数量
            offset: 偏移量
            order_by: 排序字段

        Returns:
            List[Dict]: 查询结果
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            if table == "facts":
                if self._pool is not None:
                    # 构建 SQL 查询
                    conditions = []
                    params = []
                    param_count = 1

                    for key, value in filters.items():
                        if key in ["fact_id", "subject", "predicate", "object", "namespace", "agent_id"]:
                            conditions.append(f"{key} = ${param_count}")
                            params.append(value)
                            param_count += 1
                        elif key == "min_confidence":
                            conditions.append(f"confidence >= ${param_count}")
                            params.append(value)
                            param_count += 1

                    # 过期时间过滤
                    conditions.append(f"(expires_at IS NULL OR expires_at > NOW())")

                    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
                    order_clause = f"ORDER BY {order_by}" if order_by else "ORDER BY created_at DESC"

                    query = f"""
                        SELECT fact_id, subject, predicate, object,
                               namespace, agent_id, confidence, source,
                               metadata, created_at, expires_at
                        FROM facts
                        {where_clause}
                        {order_clause}
                        LIMIT ${param_count} OFFSET ${param_count + 1}
                    """

                    async with self._pool.acquire() as conn:
                        rows = await conn.fetch(query, *params, limit, offset)

                    facts = [
                        {
                            "fact_id": row["fact_id"],
                            "subject": row["subject"],
                            "predicate": row["predicate"],
                            "object": row["object"],
                            "namespace": row["namespace"],
                            "agent_id": row["agent_id"],
                            "confidence": row["confidence"],
                            "source": row["source"],
                            "metadata": json.loads(row["metadata"]) if row["metadata"] else {},
                            "created_at": row["created_at"].isoformat(),
                            "expires_at": row["expires_at"].isoformat() if row["expires_at"] else None,
                        }
                        for row in rows
                    ]

                    self._record_operation(True, (time.time() - start_time) * 1000)
                    return facts

                # 内存回退
                filtered_facts = list(self._facts.values())

                for key, value in filters.items():
                    if key == "subject":
                        filtered_facts = [f for f in filtered_facts if f.subject == value]
                    elif key == "predicate":
                        filtered_facts = [f for f in filtered_facts if f.predicate == value]
                    elif key == "object":
                        filtered_facts = [f for f in filtered_facts if f.object == value]
                    elif key == "namespace":
                        filtered_facts = [f for f in filtered_facts if f.namespace == value]
                    elif key == "agent_id":
                        filtered_facts = [f for f in filtered_facts if f.agent_id == value]
                    elif key == "min_confidence":
                        filtered_facts = [f for f in filtered_facts if f.confidence >= value]

                # 过期过滤
                current_time = datetime.now(timezone.utc)
                filtered_facts = [f for f in filtered_facts if f.expires_at is None or f.expires_at > current_time]

                # 排序
                if order_by == "created_at DESC":
                    filtered_facts.sort(key=lambda f: f.created_at, reverse=True)
                elif order_by == "created_at ASC":
                    filtered_facts.sort(key=lambda f: f.created_at)
                elif order_by == "confidence DESC":
                    filtered_facts.sort(key=lambda f: f.confidence, reverse=True)

                # 分页
                start = offset
                end = offset + limit
                self._record_operation(True, (time.time() - start_time) * 1000)
                return [f.to_dict() for f in filtered_facts[start:end]]

            else:
                raise ValueError(f"Unknown table: {table}")

        except Exception as e:
            logger.error(f"Error querying {table}: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to query PostgreSQL: {e}")

    async def get_by_id(self, table: str, record_id: str) -> Optional[Dict[str, Any]]:
        """
        根据 ID 获取记录

        Args:
            table: 表名
            record_id: 记录 ID

        Returns:
            Optional[Dict]: 记录数据
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            if table == "facts":
                if self._pool is not None:
                    async with self._pool.acquire() as conn:
                        row = await conn.fetchrow(
                            "SELECT * FROM facts WHERE fact_id = $1",
                            record_id
                        )

                    if row:
                        fact = {
                            "fact_id": row["fact_id"],
                            "subject": row["subject"],
                            "predicate": row["predicate"],
                            "object": row["object"],
                            "namespace": row["namespace"],
                            "agent_id": row["agent_id"],
                            "confidence": row["confidence"],
                            "source": row["source"],
                            "metadata": json.loads(row["metadata"]) if row["metadata"] else {},
                            "created_at": row["created_at"].isoformat(),
                            "expires_at": row["expires_at"].isoformat() if row["expires_at"] else None,
                        }
                        self._record_operation(True, (time.time() - start_time) * 1000)
                        return fact

                # 内存回退
                if record_id in self._facts:
                    self._record_operation(True, (time.time() - start_time) * 1000)
                    return self._facts[record_id].to_dict()

                self._record_operation(True, (time.time() - start_time) * 1000)
                return None

            else:
                raise ValueError(f"Unknown table: {table}")

        except Exception as e:
            logger.error(f"Error getting {table} record {record_id}: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to get record from PostgreSQL: {e}")

    async def update(
        self,
        table: str,
        record_id: str,
        updates: Dict[str, Any]
    ) -> bool:
        """
        更新记录

        Args:
            table: 表名
            record_id: 记录 ID
            updates: 更新字段

        Returns:
            bool: 是否成功
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            if table == "facts":
                if self._pool is not None:
                    # 构建 SET 子句
                    set_clauses = []
                    params = []
                    param_count = 1

                    for key, value in updates.items():
                        if key in ["subject", "predicate", "object", "namespace", "confidence", "source"]:
                            set_clauses.append(f"{key} = ${param_count}")
                            params.append(value)
                            param_count += 1
                        elif key == "metadata":
                            set_clauses.append(f"metadata = ${param_count}")
                            params.append(json.dumps(value, ensure_ascii=False))
                            param_count += 1
                        elif key == "expires_at":
                            set_clauses.append(f"expires_at = ${param_count}")
                            params.append(value)
                            param_count += 1

                    if not set_clauses:
                        return True

                    params.append(record_id)

                    async with self._pool.acquire() as conn:
                        result = await conn.execute(
                            f"UPDATE facts SET {', '.join(set_clauses)} WHERE fact_id = ${param_count}",
                            *params
                        )

                        success = result == "UPDATE 1"
                        self._record_operation(True, (time.time() - start_time) * 1000)
                        return success

                # 内存回退
                if record_id in self._facts:
                    fact = self._facts[record_id]
                    for key, value in updates.items():
                        if hasattr(fact, key):
                            setattr(fact, key, value)
                    self._record_operation(True, (time.time() - start_time) * 1000)
                    return True

                self._record_operation(True, (time.time() - start_time) * 1000)
                return False

            else:
                raise ValueError(f"Unknown table: {table}")

        except Exception as e:
            logger.error(f"Error updating {table} record {record_id}: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to update record: {e}")

    async def delete(self, table: str, record_id: str) -> bool:
        """
        删除记录

        Args:
            table: 表名
            record_id: 记录 ID

        Returns:
            bool: 是否成功
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            if table == "facts":
                if self._pool is not None:
                    async with self._pool.acquire() as conn:
                        result = await conn.execute(
                            "DELETE FROM facts WHERE fact_id = $1",
                            record_id
                        )

                        success = result == "DELETE 1"
                        self._record_operation(True, (time.time() - start_time) * 1000)
                        return success

                # 内存回退
                if record_id in self._facts:
                    del self._facts[record_id]
                    self._record_operation(True, (time.time() - start_time) * 1000)
                    return True

                self._record_operation(True, (time.time() - start_time) * 1000)
                return False

            else:
                raise ValueError(f"Unknown table: {table}")

        except Exception as e:
            logger.error(f"Error deleting {table} record {record_id}: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to delete record: {e}")

    async def execute_sql(
        self,
        sql: str,
        params: Optional[List[Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        执行原始 SQL 查询

        Args:
            sql: SQL 语句
            params: 参数

        Returns:
            List[Dict]: 查询结果
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            if self._pool is not None:
                async with self._pool.acquire() as conn:
                    rows = await conn.fetch(sql, *(params or []))

                results = [dict(row) for row in rows]
                self._record_operation(True, (time.time() - start_time) * 1000)
                return results

            # 内存回退 - 不支持原始 SQL
            logger.warning("Cannot execute raw SQL with in-memory fallback")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError("Raw SQL not supported with in-memory fallback")

        except Exception as e:
            logger.error(f"Error executing SQL: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to execute SQL: {e}")

    async def close(self) -> None:
        """关闭连接"""
        # 注意: 不关闭共享连接池
        self._pool = None
        self._is_connected = False
        logger.debug("PostgresFactStore closed (shared pool preserved)")

    @classmethod
    async def close_shared(cls) -> None:
        """
        关闭共享连接池

        仅在应用关闭时调用
        """
        async with cls._shared_lock:
            if cls._shared_pool is not None:
                try:
                    await cls._shared_pool.close()
                    logger.info("Shared PostgreSQL fact store pool closed")
                except Exception as e:
                    logger.error(f"Error closing shared PostgreSQL pool: {e}")
                finally:
                    cls._shared_pool = None
                    cls._shared_connected = False
