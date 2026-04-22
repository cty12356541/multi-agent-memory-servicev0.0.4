"""
PostgreSQL 中期日志存储

实现中期事件日志的 PostgreSQL 存储
"""

import logging
import time
import uuid
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
import asyncio

from memory_service.stores.base import BaseStore, HealthCheckResult
from memory_service.core.exceptions import BackendUnavailableError
from memory_service.domain.entities import MemorySource, VisibilityScope
from memory_service.core.constants import PromotionStatus


logger = logging.getLogger(__name__)


class MidTermLogEvent:
    """中期日志事件"""

    def __init__(
        self,
        event_id: str,
        task_id: str,
        agent_id: str,
        event_type: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
        visibility: str = VisibilityScope.TEAM.value,
        source: str = MemorySource.AGENT_BEHAVIOR.value,
        timestamp: Optional[datetime] = None,
        promotion_status: str = PromotionStatus.NOT_PROMOTED.value,
    ):
        self.event_id = event_id
        self.task_id = task_id
        self.agent_id = agent_id
        self.event_type = event_type
        self.content = content
        self.metadata = metadata or {}
        self.visibility = visibility
        self.source = source
        self.timestamp = timestamp or datetime.now(timezone.utc)
        self.promotion_status = promotion_status

    def to_dict(self) -> Dict[str, Any]:
        return {
            "event_id": self.event_id,
            "task_id": self.task_id,
            "agent_id": self.agent_id,
            "event_type": self.event_type,
            "content": self.content,
            "metadata": self.metadata,
            "visibility": self.visibility,
            "source": self.source,
            "timestamp": self.timestamp.isoformat(),
            "promotion_status": self.promotion_status,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MidTermLogEvent":
        timestamp = data.get("timestamp")
        if isinstance(timestamp, str):
            timestamp = datetime.fromisoformat(timestamp)

        return cls(
            event_id=data["event_id"],
            task_id=data["task_id"],
            agent_id=data["agent_id"],
            event_type=data["event_type"],
            content=data["content"],
            metadata=data.get("metadata", {}),
            visibility=data.get("visibility", VisibilityScope.TEAM.value),
            source=data.get("source", MemorySource.AGENT.value),
            timestamp=timestamp,
            promotion_status=data.get("promotion_status", PromotionStatus.PENDING.value),
        )


class PostgresMidTermLogStore(BaseStore):
    """
    PostgreSQL 中期日志存储

    特性:
    - 连接池管理
    - 自动重连
    - 内存回退
    - 分页查询
    - 索引优化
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
        self._events: List[MidTermLogEvent] = []

    async def _ensure_connection(self) -> None:
        """确保 PostgreSQL 连接已建立"""
        if self._is_connected and self._pool is not None:
            return

        if self._is_connected and self._pool is None:
            now = time.monotonic()
            if now < PostgresMidTermLogStore._next_connect_retry_ts:
                return

        async with self._shared_lock:
            # 双重检查
            if self._is_connected and self._pool is not None:
                return
            if self._is_connected and self._pool is None:
                now = time.monotonic()
                if now < PostgresMidTermLogStore._next_connect_retry_ts:
                    return

            try:
                import asyncpg

                # 如果共享连接池不存在或未连接,创建新连接
                if not PostgresMidTermLogStore._shared_connected or PostgresMidTermLogStore._shared_pool is None:
                    PostgresMidTermLogStore._shared_pool = await asyncpg.create_pool(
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
                    async with PostgresMidTermLogStore._shared_pool.acquire() as conn:
                        await conn.fetchval("SELECT 1")

                    PostgresMidTermLogStore._shared_connected = True

                    logger.info(f"Created PostgreSQL connection pool at {self.host}:{self.port}")

                self._pool = PostgresMidTermLogStore._shared_pool
                self._is_connected = True

            except Exception as e:
                now = time.monotonic()
                err_msg = str(e)
                should_log = (
                    (now - PostgresMidTermLogStore._last_connect_error_log_ts) >= PostgresMidTermLogStore._fallback_notice_interval_seconds
                    or err_msg != PostgresMidTermLogStore._last_connect_error_message
                )
                if should_log:
                    logger.warning(
                        "PostgreSQL mid-term-log connection failed (fallback, retry in %.0fs): %s",
                        PostgresMidTermLogStore._connect_retry_backoff_seconds,
                        e,
                    )
                    PostgresMidTermLogStore._last_connect_error_log_ts = now
                    PostgresMidTermLogStore._last_connect_error_message = err_msg
                self._metrics.connection_errors += 1
                self._is_connected = True
                self._pool = None
                PostgresMidTermLogStore._shared_connected = False
                PostgresMidTermLogStore._next_connect_retry_ts = now + PostgresMidTermLogStore._connect_retry_backoff_seconds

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
                details={"store_size": len(self._events)}
            )

        try:
            async with self._pool.acquire() as conn:
                await conn.fetchval("SELECT 1")

            latency_ms = (time.time() - start_time) * 1000

            # 获取连接池状态
            pool_stats = {
                "min_size": self.min_size,
                "max_size": self.max_size,
                "host": f"{self.host}:{self.port}",
                "database": self.database,
            }

            return HealthCheckResult(
                healthy=True,
                latency_ms=latency_ms,
                message="OK",
                details=pool_stats
            )

        except Exception as e:
            return HealthCheckResult(
                healthy=False,
                latency_ms=(time.time() - start_time) * 1000,
                message=f"Health check failed: {e}",
                details={"fallback": "using in-memory"}
            )

    async def append(self, event: MidTermLogEvent) -> bool:
        """
        添加事件到日志

        Args:
            event: 日志事件

        Returns:
            bool: 是否成功
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            # 确保 event_id 存在
            if not event.event_id:
                event.event_id = f"evt_{uuid.uuid4().hex[:12]}"

            if self._pool is not None:
                async with self._pool.acquire() as conn:
                    await conn.execute(
                        """
                        INSERT INTO mid_term_logs (
                            event_id, task_id, agent_id, event_type,
                            content, metadata, visibility, source,
                            timestamp, promotion_status
                        ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
                        ON CONFLICT (event_id) DO UPDATE SET
                            task_id = EXCLUDED.task_id,
                            agent_id = EXCLUDED.agent_id,
                            event_type = EXCLUDED.event_type,
                            content = EXCLUDED.content,
                            metadata = EXCLUDED.metadata,
                            visibility = EXCLUDED.visibility,
                            source = EXCLUDED.source,
                            timestamp = EXCLUDED.timestamp,
                            promotion_status = EXCLUDED.promotion_status
                        """,
                        event.event_id,
                        event.task_id,
                        event.agent_id,
                        event.event_type,
                        event.content,
                        json.dumps(event.metadata, ensure_ascii=False),
                        event.visibility,
                        event.source,
                        event.timestamp,
                        event.promotion_status,
                    )

                self._record_operation(True, (time.time() - start_time) * 1000)
                return True

            # 内存回退
            self._events.append(event)
            self._record_operation(True, (time.time() - start_time) * 1000)
            return True

        except Exception as e:
            logger.error(f"Error appending event {event.event_id}: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to append to PostgreSQL: {e}")

    async def query(
        self,
        filters: Dict[str, Any],
        limit: int = 100,
        offset: int = 0,
        order_by: Optional[str] = None,
    ) -> List[MidTermLogEvent]:
        """
        查询事件日志

        Args:
            filters: 过滤条件 (task_id, agent_id, event_type, visibility, etc.)
            limit: 返回数量限制
            offset: 偏移量

        Returns:
            List[MidTermLogEvent]: 事件列表
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            if self._pool is not None:
                # 构建 SQL 查询
                conditions = []
                params = []
                param_count = 1

                for key, value in filters.items():
                    if key in ["task_id", "agent_id", "event_type", "visibility", "source", "promotion_status"]:
                        conditions.append(f"{key} = ${param_count}")
                        params.append(value)
                        param_count += 1
                    elif key == "event_type_in":
                        conditions.append(f"event_type = ANY(${param_count})")
                        params.append(value)
                        param_count += 1

                where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
                effective_order_by = order_by or filters.get("order_by", "timestamp DESC")

                query = f"""
                    SELECT event_id, task_id, agent_id, event_type,
                           content, metadata, visibility, source,
                           timestamp, promotion_status
                    FROM mid_term_logs
                    {where_clause}
                    ORDER BY {effective_order_by}
                    LIMIT ${param_count} OFFSET ${param_count + 1}
                """

                async with self._pool.acquire() as conn:
                    rows = await conn.fetch(query, *params, limit, offset)

                events = [
                    MidTermLogEvent(
                        event_id=row["event_id"],
                        task_id=row["task_id"],
                        agent_id=row["agent_id"],
                        event_type=row["event_type"],
                        content=row["content"],
                        metadata=json.loads(row["metadata"]) if row["metadata"] else {},
                        visibility=row["visibility"],
                        source=row["source"],
                        timestamp=row["timestamp"],
                        promotion_status=row["promotion_status"],
                    )
                    for row in rows
                ]

                self._record_operation(True, (time.time() - start_time) * 1000)
                return events

            # 内存回退
            filtered_events = self._events

            for key, value in filters.items():
                if key == "task_id":
                    filtered_events = [e for e in filtered_events if e.task_id == value]
                elif key == "agent_id":
                    filtered_events = [e for e in filtered_events if e.agent_id == value]
                elif key == "event_type":
                    filtered_events = [e for e in filtered_events if e.event_type == value]
                elif key == "event_type_in" and isinstance(value, list):
                    filtered_events = [e for e in filtered_events if e.event_type in value]
                elif key == "visibility":
                    filtered_events = [e for e in filtered_events if e.visibility == value]

            # 排序
            effective_order_by = order_by or filters.get("order_by", "timestamp DESC")
            if effective_order_by == "timestamp DESC":
                filtered_events.sort(key=lambda e: e.timestamp, reverse=True)
            elif effective_order_by == "timestamp ASC":
                filtered_events.sort(key=lambda e: e.timestamp)

            # 分页
            start = offset
            end = offset + limit
            self._record_operation(True, (time.time() - start_time) * 1000)
            return filtered_events[start:end]

        except Exception as e:
            logger.error(f"Error querying events: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to query PostgreSQL: {e}")

    async def get_by_id(self, event_id: str) -> Optional[MidTermLogEvent]:
        """
        根据 ID 获取事件

        Args:
            event_id: 事件 ID

        Returns:
            Optional[MidTermLogEvent]: 事件对象,不存在则返回 None
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            if self._pool is not None:
                async with self._pool.acquire() as conn:
                    row = await conn.fetchrow(
                        "SELECT * FROM mid_term_logs WHERE event_id = $1",
                        event_id
                    )

                if row:
                    event = MidTermLogEvent(
                        event_id=row["event_id"],
                        task_id=row["task_id"],
                        agent_id=row["agent_id"],
                        event_type=row["event_type"],
                        content=row["content"],
                        metadata=json.loads(row["metadata"]) if row["metadata"] else {},
                        visibility=row["visibility"],
                        source=row["source"],
                        timestamp=row["timestamp"],
                        promotion_status=row["promotion_status"],
                    )
                    self._record_operation(True, (time.time() - start_time) * 1000)
                    return event

            # 内存回退
            for event in self._events:
                if event.event_id == event_id:
                    self._record_operation(True, (time.time() - start_time) * 1000)
                    return event

            self._record_operation(True, (time.time() - start_time) * 1000)
            return None

        except Exception as e:
            logger.error(f"Error getting event {event_id}: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to get event from PostgreSQL: {e}")

    async def list_by_task(
        self,
        task_id: str,
        event_type: Optional[str] = None
    ) -> List[MidTermLogEvent]:
        """
        列出任务的所有事件

        Args:
            task_id: 任务 ID
            event_type: 可选的事件类型过滤

        Returns:
            List[MidTermLogEvent]: 事件列表
        """
        filters = {"task_id": task_id}
        if event_type:
            filters["event_type"] = event_type

        return await self.query(filters, limit=1000)

    async def update_promotion_status(
        self,
        event_id: str,
        status: str
    ) -> bool:
        """
        更新事件的晋升状态

        Args:
            event_id: 事件 ID
            status: 新状态

        Returns:
            bool: 是否成功
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            if self._pool is not None:
                async with self._pool.acquire() as conn:
                    result = await conn.execute(
                        "UPDATE mid_term_logs SET promotion_status = $1 WHERE event_id = $2",
                        status,
                        event_id
                    )

                    success = result == "UPDATE 1"

                    self._record_operation(True, (time.time() - start_time) * 1000)
                    return success

            # 内存回退
            for event in self._events:
                if event.event_id == event_id:
                    event.promotion_status = status
                    self._record_operation(True, (time.time() - start_time) * 1000)
                    return True

            self._record_operation(True, (time.time() - start_time) * 1000)
            return False

        except Exception as e:
            logger.error(f"Error updating promotion status for {event_id}: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to update promotion status: {e}")

    async def count(self, filters: Optional[Dict[str, Any]] = None) -> int:
        """
        统计事件数量

        Args:
            filters: 可选的过滤条件

        Returns:
            int: 事件数量
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            if self._pool is not None:
                conditions = []
                params = []
                param_count = 1

                if filters:
                    for key, value in filters.items():
                        if key in ["task_id", "agent_id", "event_type", "visibility", "promotion_status"]:
                            conditions.append(f"{key} = ${param_count}")
                            params.append(value)
                            param_count += 1

                where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

                async with self._pool.acquire() as conn:
                    count = await conn.fetchval(
                        f"SELECT COUNT(*) FROM mid_term_logs {where_clause}",
                        *params
                    )

                self._record_operation(True, (time.time() - start_time) * 1000)
                return count

            # 内存回退
            filtered_events = self._events

            if filters:
                for key, value in filters.items():
                    if key == "task_id":
                        filtered_events = [e for e in filtered_events if e.task_id == value]
                    elif key == "agent_id":
                        filtered_events = [e for e in filtered_events if e.agent_id == value]
                    elif key == "event_type":
                        filtered_events = [e for e in filtered_events if e.event_type == value]

            self._record_operation(True, (time.time() - start_time) * 1000)
            return len(filtered_events)

        except Exception as e:
            logger.error(f"Error counting events: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to count events: {e}")

    async def delete_by_id(self, event_id: str) -> bool:
        """根据事件 ID 删除记录。"""
        start_time = time.time()
        try:
            await self._ensure_connection()

            if self._pool is not None:
                async with self._pool.acquire() as conn:
                    result = await conn.execute(
                        "DELETE FROM mid_term_logs WHERE event_id = $1",
                        event_id,
                    )
                success = result == "DELETE 1"
                self._record_operation(True, (time.time() - start_time) * 1000)
                return success

            # 内存回退
            before = len(self._events)
            self._events = [e for e in self._events if e.event_id != event_id]
            success = len(self._events) < before
            self._record_operation(True, (time.time() - start_time) * 1000)
            return success

        except Exception as e:
            logger.error(f"Error deleting event {event_id}: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to delete event from PostgreSQL: {e}")

    async def close(self) -> None:
        """关闭连接"""
        # 注意: 不关闭共享连接池
        self._pool = None
        self._is_connected = False
        logger.debug("PostgresMidTermLogStore closed (shared pool preserved)")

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
                    logger.info("Shared PostgreSQL connection pool closed")
                except Exception as e:
                    logger.error(f"Error closing shared PostgreSQL pool: {e}")
                finally:
                    cls._shared_pool = None
                    cls._shared_connected = False


# Import json at module level for json.dumps/loads
import json
