"""
PostgreSQL 关系事实存储

实现长期记忆的关系型事实存储
"""

import logging
import time
import uuid
import json
import os
from typing import List, Optional, Dict, Any, Tuple
from datetime import datetime, timezone
import asyncio

from memory_service.stores.base import BaseRelationalStore, HealthCheckResult
from memory_service.core.exceptions import BackendUnavailableError


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Domain dictionary singleton – loaded once, shared across all instances
# ---------------------------------------------------------------------------
_domain_dict_cache: Optional[Dict[str, Any]] = None


def _load_domain_dictionary() -> Dict[str, Any]:
    """Load and cache the domain dictionary from configs/domain_dictionary.json."""
    global _domain_dict_cache
    if _domain_dict_cache is not None:
        return _domain_dict_cache

    candidates = [
        os.path.join(os.path.dirname(__file__), "..", "..", "..", "configs", "domain_dictionary.json"),
        os.path.join(os.getcwd(), "configs", "domain_dictionary.json"),
    ]

    for path in candidates:
        abs_path = os.path.normpath(path)
        if os.path.isfile(abs_path):
            try:
                with open(abs_path, "r", encoding="utf-8") as f:
                    _domain_dict_cache = json.load(f)
                logger.info(f"Loaded domain dictionary from {abs_path}")
                return _domain_dict_cache
            except Exception as e:
                logger.warning(f"Failed to load domain dictionary from {abs_path}: {e}")

    _domain_dict_cache = {}
    logger.warning("Domain dictionary not found; entity_type auto-classification disabled")
    return _domain_dict_cache


# Predicate-based fallback classification rules
_PREDICATE_TYPE_RULES: List[Tuple[str, str]] = [
    ("半径", "EQUIPMENT"),
    ("负载", "EQUIPMENT"),
    ("精度", "EQUIPMENT_SPEC"),
    ("灵敏度", "EQUIPMENT_SPEC"),
    ("速度", "EQUIPMENT_SPEC"),
    ("功率", "EQUIPMENT_SPEC"),
    ("重量", "EQUIPMENT_SPEC"),
    ("电压", "EQUIPMENT_SPEC"),
    ("通信", "TECHNOLOGY"),
    ("协议", "TECHNOLOGY"),
]


def _classify_entity(subject: str, predicate: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Classify a fact's subject into (entity_type, domain).

    Lookup order:
    1. Exact match in domain dictionary ``terms`` → use its ``type``, domain = "industrial"
    2. Fallback: match predicate keywords → infer entity_type, domain = "industrial"
    3. No match → (None, "general")
    """
    dd = _load_domain_dictionary()
    terms = dd.get("terms", {})

    # 1. Exact subject match
    entry = terms.get(subject)
    if entry:
        return entry.get("type"), "industrial"

    # 2. Predicate keyword fallback
    for keyword, etype in _PREDICATE_TYPE_RULES:
        if keyword in predicate:
            return etype, "industrial"

    # 3. No match
    return None, "general"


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
        entity_type: Optional[str] = None,
        domain: Optional[str] = None,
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
        self.entity_type = entity_type
        self.domain = domain

    def to_dict(self) -> Dict[str, Any]:
        result = {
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
        if self.entity_type is not None:
            result["entity_type"] = self.entity_type
        if self.domain is not None:
            result["domain"] = self.domain
        return result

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
            entity_type=data.get("entity_type"),
            domain=data.get("domain"),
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
    _connect_retry_backoff_seconds = 30.0
    _fallback_notice_interval_seconds = 60.0
    _next_connect_retry_ts = 0.0
    _last_connect_error_log_ts = 0.0
    _last_connect_error_message = ""
    _last_fallback_notice_ts = 0.0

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
        if self._is_connected and self._pool is not None:
            return

        if self._is_connected and self._pool is None:
            now = time.monotonic()
            if now < PostgresFactStore._next_connect_retry_ts:
                return

        async with self._shared_lock:
            # 双重检查
            if self._is_connected and self._pool is not None:
                return
            if self._is_connected and self._pool is None:
                now = time.monotonic()
                if now < PostgresFactStore._next_connect_retry_ts:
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
                now = time.monotonic()
                err_msg = str(e)
                should_log = (
                    (now - PostgresFactStore._last_connect_error_log_ts) >= PostgresFactStore._fallback_notice_interval_seconds
                    or err_msg != PostgresFactStore._last_connect_error_message
                )
                if should_log:
                    logger.warning(
                        "PostgreSQL fact-store connection failed (fallback, retry in %.0fs): %s",
                        PostgresFactStore._connect_retry_backoff_seconds,
                        e,
                    )
                    PostgresFactStore._last_connect_error_log_ts = now
                    PostgresFactStore._last_connect_error_message = err_msg
                self._metrics.connection_errors += 1
                self._is_connected = True
                self._pool = None
                PostgresFactStore._shared_connected = False
                PostgresFactStore._next_connect_retry_ts = now + PostgresFactStore._connect_retry_backoff_seconds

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

                # Auto-classify entity_type / domain if not already set
                if fact.entity_type is None and fact.domain is None:
                    fact.entity_type, fact.domain = _classify_entity(
                        fact.subject, fact.predicate
                    )

                if self._pool is not None:
                    async with self._pool.acquire() as conn:
                        await conn.execute(
                            """
                            INSERT INTO facts (
                                fact_id, subject, predicate, object,
                                namespace, agent_id, confidence, source,
                                metadata, created_at, expires_at,
                                entity_type, domain
                            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
                            ON CONFLICT (fact_id) DO UPDATE SET
                                subject = EXCLUDED.subject,
                                predicate = EXCLUDED.predicate,
                                object = EXCLUDED.object,
                                confidence = EXCLUDED.confidence,
                                metadata = EXCLUDED.metadata,
                                expires_at = EXCLUDED.expires_at,
                                entity_type = EXCLUDED.entity_type,
                                domain = EXCLUDED.domain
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
                            fact.entity_type,
                            fact.domain,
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
                        if key in ["fact_id", "subject", "predicate", "object", "namespace", "agent_id", "entity_type", "domain"]:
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
                               metadata, created_at, expires_at,
                               entity_type, domain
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
                            "entity_type": row["entity_type"],
                            "domain": row["domain"],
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
                    elif key == "entity_type":
                        filtered_facts = [f for f in filtered_facts if f.entity_type == value]
                    elif key == "domain":
                        filtered_facts = [f for f in filtered_facts if f.domain == value]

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
                            "entity_type": row.get("entity_type"),
                            "domain": row.get("domain"),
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
                        if key in ["subject", "predicate", "object", "namespace", "confidence", "source", "entity_type", "domain"]:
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

    async def batch_insert(self, table: str, records: List[Dict[str, Any]]) -> List[str]:
        """
        Batch-insert multiple records in a single database round-trip.

        Args:
            table: Table name (must be "facts").
            records: List of record dicts to insert.

        Returns:
            List of inserted fact IDs.
        """
        start_time = time.time()

        if not records:
            return []

        try:
            await self._ensure_connection()

            if table == "facts":
                facts = []
                for data in records:
                    fact = Fact.from_dict(data)
                    if not fact.fact_id:
                        fact.fact_id = f"fact_{uuid.uuid4().hex[:12]}"
                    # Auto-classify entity_type / domain if not already set
                    if fact.entity_type is None and fact.domain is None:
                        fact.entity_type, fact.domain = _classify_entity(
                            fact.subject, fact.predicate
                        )
                    facts.append(fact)

                if self._pool is not None:
                    async with self._pool.acquire() as conn:
                        await conn.executemany(
                            """
                            INSERT INTO facts (
                                fact_id, subject, predicate, object,
                                namespace, agent_id, confidence, source,
                                metadata, created_at, expires_at,
                                entity_type, domain
                            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
                            ON CONFLICT (fact_id) DO UPDATE SET
                                subject = EXCLUDED.subject,
                                predicate = EXCLUDED.predicate,
                                object = EXCLUDED.object,
                                confidence = EXCLUDED.confidence,
                                metadata = EXCLUDED.metadata,
                                expires_at = EXCLUDED.expires_at,
                                entity_type = EXCLUDED.entity_type,
                                domain = EXCLUDED.domain
                            """,
                            [
                                (
                                    f.fact_id, f.subject, f.predicate, f.object,
                                    f.namespace, f.agent_id, f.confidence, f.source,
                                    json.dumps(f.metadata, ensure_ascii=False),
                                    f.created_at, f.expires_at,
                                    f.entity_type, f.domain,
                                )
                                for f in facts
                            ],
                        )

                    self._record_operation(True, (time.time() - start_time) * 1000)
                    return [f.fact_id for f in facts]

                # Memory fallback
                for fact in facts:
                    self._facts[fact.fact_id] = fact
                self._record_operation(True, (time.time() - start_time) * 1000)
                return [f.fact_id for f in facts]

            else:
                raise ValueError(f"Unknown table: {table}")

        except Exception as e:
            logger.error(f"Error batch-inserting to {table}: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to batch-insert to PostgreSQL: {e}")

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
            now = time.monotonic()
            if (now - PostgresFactStore._last_fallback_notice_ts) >= PostgresFactStore._fallback_notice_interval_seconds:
                logger.info("PostgreSQL fact-store in-memory fallback active: raw SQL execution is disabled")
                PostgresFactStore._last_fallback_notice_ts = now
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError("Raw SQL not supported with in-memory fallback")

        except Exception as e:
            if "Raw SQL not supported with in-memory fallback" not in str(e):
                logger.error(f"Error executing SQL: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to execute SQL: {e}")

    # ------------------------------------------------------------------
    # Intelligent query routing by entity type
    # ------------------------------------------------------------------

    def _extract_entity_types_from_text(self, query_text: str) -> Dict[str, str]:
        """Extract domain entities from *query_text* and return {entity: entity_type}.

        Uses the cached domain dictionary ``terms`` and ``entity_type_map`` for
        lookup.  Longer terms are matched first to avoid partial overlaps
        (e.g. "UR10e" before "UR10").
        """
        dd = _load_domain_dictionary()
        if not dd:
            return {}

        entity_type_map: Dict[str, str] = dd.get("entity_type_map", {})
        terms: Dict[str, Any] = dd.get("terms", {})

        # Build candidate list: terms keys + aliases
        candidates: Dict[str, str] = {}
        for name, info in terms.items():
            if not isinstance(info, dict):
                continue
            etype = info.get("type") or entity_type_map.get(name)
            if etype:
                candidates[name] = etype
                for alias in info.get("aliases", []):
                    if alias and alias not in candidates:
                        candidates[alias] = etype

        # Sort by length descending so longest match wins
        sorted_terms = sorted(candidates.keys(), key=len, reverse=True)
        text_lower = query_text.lower()

        found: Dict[str, str] = {}
        for term in sorted_terms:
            if term.lower() in text_lower:
                # Avoid over-matching: skip if already covered by a longer match
                if any(term in existing for existing in found):
                    continue
                found[term] = candidates[term]

        return found

    async def query_routed(
        self,
        query_text: str,
        namespace: str,
        limit: int = 10,
        *,
        agent_id: Optional[str] = None,
        min_confidence: float = 0.3,
    ) -> List[Dict[str, Any]]:
        """Query facts with intelligent routing by entity type.

        Steps:
        1. Extract key entities from *query_text* using the domain dictionary.
        2. Look up each entity's ``entity_type``.
        3. **Narrow search**: query with ``entity_type`` filter for matched types.
        4. **Fallback**: if narrow results < *limit*, expand to full namespace.
        5. Deduplicate and return, narrow-search results first.

        Args:
            query_text: Natural language query text.
            namespace: Tenant / workspace namespace.
            limit: Maximum results to return.
            agent_id: Optional agent filter.
            min_confidence: Minimum confidence threshold.

        Returns:
            List of fact dicts, prioritised by entity-type match.
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            # --- Step 1-2: entity extraction & type lookup ---
            matched_entities = self._extract_entity_types_from_text(query_text)
            # Collect unique types to route on
            entity_types = set(matched_entities.values())

            if entity_types:
                entity_names = ", ".join(matched_entities.keys())
                type_names = ", ".join(entity_types)
                logger.debug(
                    "Query routed: entities=[%s] → types=[%s]", entity_names, type_names
                )

            # --- Step 3: narrow search (per entity_type) ---
            narrow_results: List[Dict[str, Any]] = []
            seen_ids: set = set()

            if entity_types:
                for etype in entity_types:
                    base_filters: Dict[str, Any] = {
                        "namespace": namespace,
                        "entity_type": etype,
                        "min_confidence": min_confidence,
                    }
                    if agent_id:
                        base_filters["agent_id"] = agent_id

                    try:
                        rows = await self.query(
                            table="facts",
                            filters=base_filters,
                            limit=limit,
                        )
                        for row in rows:
                            fid = row.get("fact_id", "")
                            if fid and fid not in seen_ids:
                                narrow_results.append(row)
                                seen_ids.add(fid)
                    except Exception as exc:
                        logger.warning(f"Routed narrow query failed for type={etype}: {exc}")

            # --- Step 4: fallback to full namespace if needed ---
            fallback_results: List[Dict[str, Any]] = []
            if len(narrow_results) < limit:
                fallback_filters: Dict[str, Any] = {
                    "namespace": namespace,
                    "min_confidence": min_confidence,
                }
                if agent_id:
                    fallback_filters["agent_id"] = agent_id
                try:
                    all_rows = await self.query(
                        table="facts",
                        filters=fallback_filters,
                        limit=limit * 2,
                    )
                    for row in all_rows:
                        fid = row.get("fact_id", "")
                        if fid and fid not in seen_ids:
                            fallback_results.append(row)
                            seen_ids.add(fid)
                except Exception as exc:
                    logger.warning(f"Routed fallback query failed: {exc}")

            # --- Step 5: merge (narrow first) and return ---
            merged = narrow_results + fallback_results
            merged = merged[:limit]

            elapsed = (time.time() - start_time) * 1000
            logger.info(
                f"query_routed: narrow={len(narrow_results)}, "
                f"fallback={len(fallback_results)}, "
                f"returned={len(merged)}, "
                f"types={entity_types or 'none'}, "
                f"elapsed={elapsed:.1f}ms"
            )
            self._record_operation(True, elapsed)
            return merged

        except Exception as e:
            logger.error(f"query_routed error: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            # Graceful fallback to regular query
            try:
                base_filters: Dict[str, Any] = {"namespace": namespace, "min_confidence": min_confidence}
                if agent_id:
                    base_filters["agent_id"] = agent_id
                return await self.query(table="facts", filters=base_filters, limit=limit)
            except Exception:
                return []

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
