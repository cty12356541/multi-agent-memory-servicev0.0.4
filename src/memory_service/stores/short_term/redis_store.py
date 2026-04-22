"""
Redis 短期记忆存储

实现短期记忆的 Redis 存储,支持 TTL 和内存回退
"""

import json
import logging
import time
from typing import Optional, Dict, Any
import asyncio

from memory_service.stores.base import BaseStore, HealthCheckResult
from memory_service.core.exceptions import BackendUnavailableError
from memory_service.domain.entities import MemoryBlock


logger = logging.getLogger(__name__)


class RedisShortTermStore(BaseStore):
    """
    Redis 短期记忆存储

    特性:
    - 共享连接池(类级别)
    - 自动重连
    - 内存回退(连接失败时)
    - Pipeline 批处理支持
    - 健康检查
    - 指标收集
    """

    # 类级别的共享连接
    _shared_client = None
    _shared_connected = False
    _shared_lock_by_loop: Dict[int, asyncio.Lock] = {}
    _shared_loop_id: Optional[int] = None

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)

        # Redis 配置
        self.host = config.get("host", "localhost")
        self.port = config.get("port", 6379)
        self.db = config.get("db", 0)
        self.password = config.get("password")
        self.default_ttl = int(config.get("ttl_seconds") or 3600)
        self.connection_timeout = config.get("connection_timeout", 5)
        self.socket_timeout = config.get("socket_timeout", 5)

        # 内部状态
        self._client = None
        self._memory_store: Dict[str, tuple[Any, float]] = {}  # (value, expire_time)

    @classmethod
    def _get_loop_lock(cls) -> asyncio.Lock:
        loop_id = id(asyncio.get_running_loop())
        lock = cls._shared_lock_by_loop.get(loop_id)
        if lock is None:
            lock = asyncio.Lock()
            cls._shared_lock_by_loop[loop_id] = lock
        return lock

    async def _ensure_connection(self) -> None:
        """确保 Redis 连接已建立"""
        current_loop_id = id(asyncio.get_running_loop())

        if self._is_connected and RedisShortTermStore._shared_loop_id == current_loop_id:
            return

        async with self._get_loop_lock():
            # 双重检查
            if self._is_connected and RedisShortTermStore._shared_loop_id == current_loop_id:
                return

            try:
                import redis.asyncio as redis

                # Async client is loop-bound. Recreate when loop changes.
                if (
                    RedisShortTermStore._shared_client is not None
                    and RedisShortTermStore._shared_loop_id != current_loop_id
                ):
                    try:
                        await RedisShortTermStore._shared_client.close()
                    except Exception:
                        pass
                    RedisShortTermStore._shared_client = None
                    RedisShortTermStore._shared_connected = False
                    RedisShortTermStore._shared_loop_id = None

                # 如果共享连接不存在或未连接,创建新连接
                if (
                    not RedisShortTermStore._shared_connected
                    or RedisShortTermStore._shared_client is None
                ):
                    RedisShortTermStore._shared_client = redis.Redis(
                        host=self.host,
                        port=self.port,
                        db=self.db,
                        password=self.password,
                        decode_responses=True,
                        socket_connect_timeout=self.connection_timeout,
                        socket_timeout=self.socket_timeout,
                        retry_on_timeout=True,
                        retry_on_error=[redis.ConnectionError, redis.TimeoutError],
                    )

                    # 测试连接
                    await RedisShortTermStore._shared_client.ping()
                    RedisShortTermStore._shared_connected = True
                    RedisShortTermStore._shared_loop_id = current_loop_id

                    logger.info(f"Connected to Redis at {self.host}:{self.port}")

                self._client = RedisShortTermStore._shared_client
                self._is_connected = RedisShortTermStore._shared_connected

            except Exception as e:
                logger.warning(f"Redis connection failed: {e}, using in-memory fallback")
                self._metrics.connection_errors += 1
                self._is_connected = False
                self._client = None
                RedisShortTermStore._shared_connected = False
                RedisShortTermStore._shared_loop_id = None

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
                    details={"fallback": "using in-memory"},
                )

        if self._client is None:
            # 使用内存回退
            return HealthCheckResult(
                healthy=True,
                latency_ms=(time.time() - start_time) * 1000,
                message="Using in-memory fallback",
                details={"store_size": len(self._memory_store)},
            )

        try:
            await self._client.ping()
            latency_ms = (time.time() - start_time) * 1000

            # 获取 Redis 信息
            info = await self._client.info("memory")
            used_memory = info.get("used_memory_human", "unknown")

            return HealthCheckResult(
                healthy=True,
                latency_ms=latency_ms,
                message="OK",
                details={
                    "host": f"{self.host}:{self.port}",
                    "db": self.db,
                    "used_memory": used_memory,
                    "connected_clients": await self._client.client_count()
                    if hasattr(self._client, "client_count")
                    else "unknown",
                },
            )

        except Exception as e:
            return HealthCheckResult(
                healthy=False,
                latency_ms=(time.time() - start_time) * 1000,
                message=f"Health check failed: {e}",
                details={"fallback": "using in-memory"},
            )

    async def get(self, key: str) -> Optional[MemoryBlock]:
        """
        获取短期记忆

        Args:
            key: 记忆键(命名空间)

        Returns:
            Optional[MemoryBlock]: 记忆对象,不存在则返回 None
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            if self._client is not None:
                value = await self._client.get(key)
                if value:
                    data = json.loads(value)
                    memory = MemoryBlock.from_dict(data)
                    self._record_operation(True, (time.time() - start_time) * 1000)
                    return memory

            # 回退到内存存储
            if key in self._memory_store:
                value, expire_time = self._memory_store[key]
                if expire_time is None or time.time() < expire_time:
                    self._record_operation(True, (time.time() - start_time) * 1000)
                    return value
                else:
                    # 过期,删除
                    del self._memory_store[key]

            self._record_operation(True, (time.time() - start_time) * 1000)
            return None

        except Exception as e:
            logger.error(f"Error getting key {key}: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to get from Redis: {e}")

    async def set(self, key: str, memory: MemoryBlock, ttl_seconds: Optional[int] = None) -> bool:
        """
        设置短期记忆

        Args:
            key: 记忆键(命名空间)
            memory: 记忆对象
            ttl_seconds: TTL 秒数,None 则使用默认值

        Returns:
            bool: 是否成功
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            ttl = int(ttl_seconds) if ttl_seconds is not None else self.default_ttl
            data = json.dumps(memory.to_dict(), ensure_ascii=False)

            if self._client is not None:
                await self._client.setex(key, ttl, data)
                self._record_operation(True, (time.time() - start_time) * 1000)
                return True

            # 回退到内存存储
            expire_time = time.time() + ttl if ttl > 0 else None
            self._memory_store[key] = (memory, expire_time)
            self._record_operation(True, (time.time() - start_time) * 1000)
            return True

        except Exception as e:
            logger.error(f"Error setting key {key}: {e}")
            if "Event loop is closed" in str(e):
                # Best-effort self-heal for loop-bound redis client.
                self._is_connected = False
                self._client = None
                RedisShortTermStore._shared_connected = False
                RedisShortTermStore._shared_client = None
                RedisShortTermStore._shared_loop_id = None
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to set to Redis: {e}")

    async def build_inverted_index_for_memory(
        self, namespace: str, mem_id: str, keywords: list[str]
    ) -> None:
        """
        为记忆构建轻量倒排索引.

        将关键词映射到 memory id，供短期检索快速过滤使用。
        """
        if not keywords or not mem_id:
            return

        try:
            await self._ensure_connection()
            normalized = [
                str(k).strip().lower()
                for k in keywords
                if str(k).strip()
            ]
            if not normalized:
                return

            if self._client is not None:
                # Redis set-based inverted index:
                # idx:{namespace}:{keyword} -> set(mem_id)
                pipe = self._client.pipeline()
                for kw in normalized:
                    pipe.sadd(f"idx:{namespace}:{kw}", mem_id)
                    pipe.expire(f"idx:{namespace}:{kw}", self.default_ttl)
                await pipe.execute()
                return

            # In-memory fallback: keep only shape-compatible marker entries.
            expire_time = time.time() + self.default_ttl if self.default_ttl > 0 else None
            for kw in normalized:
                idx_key = f"idx:{namespace}:{kw}"
                existing = self._memory_store.get(idx_key)
                if existing:
                    value, _ = existing
                    if isinstance(value, set):
                        value.add(mem_id)
                        self._memory_store[idx_key] = (value, expire_time)
                        continue
                self._memory_store[idx_key] = ({mem_id}, expire_time)
        except Exception:
            logger.exception("Failed to build inverted index for memory %s", mem_id)

    async def merge(
        self, key: str, updates: Dict[str, Any], ttl_seconds: Optional[int] = None
    ) -> bool:
        """
        合并更新到已有记忆

        Args:
            key: 记忆键
            updates: 更新字段
            ttl_seconds: 新的 TTL

        Returns:
            bool: 是否成功
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            # 获取现有记忆
            memory = await self.get(key)
            if memory is None:
                # 不存在,创建新记忆
                new_memory = MemoryBlock.from_dict(updates)
                return await self.set(key, new_memory, ttl_seconds)

            # 合并更新
            memory_dict = memory.to_dict()
            memory_dict.update(updates)
            updated_memory = MemoryBlock.from_dict(memory_dict)

            return await self.set(key, updated_memory, ttl_seconds)

        except Exception as e:
            logger.error(f"Error merging key {key}: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to merge in Redis: {e}")

    async def delete(self, key: str) -> bool:
        """
        删除记忆

        Args:
            key: 记忆键

        Returns:
            bool: 是否成功
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            deleted = False

            if self._client is not None:
                result = await self._client.delete(key)
                deleted = result > 0

            # 同时删除内存回退中的数据
            if key in self._memory_store:
                del self._memory_store[key]
                deleted = True

            self._record_operation(True, (time.time() - start_time) * 1000)
            return deleted

        except Exception as e:
            logger.error(f"Error deleting key {key}: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to delete from Redis: {e}")

    async def expire(self, key: str, ttl_seconds: int) -> bool:
        """
        设置记忆过期时间

        Args:
            key: 记忆键
            ttl_seconds: TTL 秒数

        Returns:
            bool: 是否成功
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            if self._client is not None:
                result = await self._client.expire(key, ttl_seconds)
                self._record_operation(True, (time.time() - start_time) * 1000)
                return result

            # 内存回退
            if key in self._memory_store:
                value, _ = self._memory_store[key]
                expire_time = time.time() + ttl_seconds if ttl_seconds > 0 else None
                self._memory_store[key] = (value, expire_time)
                self._record_operation(True, (time.time() - start_time) * 1000)
                return True

            self._record_operation(True, (time.time() - start_time) * 1000)
            return False

        except Exception as e:
            logger.error(f"Error setting expiry for key {key}: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to set expiry in Redis: {e}")

    async def keys(self, pattern: str = "*") -> list[str]:
        """
        查找匹配的键

        Args:
            pattern: 键模式(如 "tenant:*")

        Returns:
            List[str]: 键列表
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            if self._client is not None:
                keys = await self._client.keys(pattern)
                self._record_operation(True, (time.time() - start_time) * 1000)
                return keys

            # 内存回退
            import fnmatch

            keys = [k for k in self._memory_store.keys() if fnmatch.fnmatch(k, pattern)]
            self._record_operation(True, (time.time() - start_time) * 1000)
            return keys

        except Exception as e:
            logger.error(f"Error getting keys with pattern {pattern}: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to get keys from Redis: {e}")

    async def pipeline_set(
        self, items: Dict[str, MemoryBlock], ttl_seconds: Optional[int] = None
    ) -> int:
        """
        批量设置(使用 Pipeline)

        Args:
            items: {key: memory} 字典
            ttl_seconds: TTL 秒数

        Returns:
            int: 成功设置的数量
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            ttl = int(ttl_seconds) if ttl_seconds is not None else self.default_ttl

            if self._client is not None:
                pipe = self._client.pipeline()

                for key, memory in items.items():
                    data = json.dumps(memory.to_dict(), ensure_ascii=False)
                    pipe.setex(key, ttl, data)

                results = await pipe.execute()
                success_count = sum(1 for r in results if r)

                self._record_operation(True, (time.time() - start_time) * 1000)
                return success_count

            # 内存回退
            expire_time = time.time() + ttl if ttl > 0 else None
            for key, memory in items.items():
                self._memory_store[key] = (memory, expire_time)

            self._record_operation(True, (time.time() - start_time) * 1000)
            return len(items)

        except Exception as e:
            logger.error(f"Error in pipeline set: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to execute pipeline in Redis: {e}")

    async def clear_memory_fallback(self) -> int:
        """
        清理过期的内存回退数据

        Returns:
            int: 清理的数量
        """
        current_time = time.time()
        expired_keys = []

        for key, (_, expire_time) in self._memory_store.items():
            if expire_time is not None and current_time >= expire_time:
                expired_keys.append(key)

        for key in expired_keys:
            del self._memory_store[key]

        if expired_keys:
            logger.debug(f"Cleared {len(expired_keys)} expired keys from memory fallback")

        return len(expired_keys)

    async def scan_keys(self, pattern: str = "*", count: int = 100) -> list[str]:
        """
        Non-blocking SCAN for keys matching a pattern.

        Uses Redis SCAN (cursor-based) instead of KEYS (blocking) to avoid
        blocking the Redis event loop.  Returns up to *count* keys.

        Args:
            pattern: Key glob pattern (e.g. "tenant:*").
            count: Maximum number of keys to return.

        Returns:
            List of matching key strings.
        """
        start_time = time.time()
        try:
            await self._ensure_connection()

            if self._client is not None:
                collected: list[str] = []
                cursor: int = 0
                while True:
                    cursor, batch = await self._client.scan(
                        cursor=cursor, match=pattern, count=min(count, 100)
                    )
                    collected.extend(batch)
                    if cursor == 0 or len(collected) >= count:
                        break
                self._record_operation(True, (time.time() - start_time) * 1000)
                return collected[:count]

            # Memory fallback
            import fnmatch
            keys = [k for k in self._memory_store.keys() if fnmatch.fnmatch(k, pattern)]
            self._record_operation(True, (time.time() - start_time) * 1000)
            return keys[:count]
        except Exception as e:
            logger.error(f"Error scanning keys with pattern {pattern}: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            return []

    async def mget_blocks(self, keys: list[str]) -> Dict[str, MemoryBlock]:
        """
        Fetch multiple MemoryBlocks in a single Redis round-trip (MGET).

        Args:
            keys: List of Redis keys to fetch.

        Returns:
            Dict mapping key -> MemoryBlock for keys that exist.
        """
        start_time = time.time()
        if not keys:
            return {}
        try:
            await self._ensure_connection()

            if self._client is not None:
                values = await self._client.mget(keys)
                result: Dict[str, MemoryBlock] = {}
                for key, raw in zip(keys, values):
                    if raw is not None:
                        try:
                            data = json.loads(raw)
                            result[key] = MemoryBlock.from_dict(data)
                        except Exception:
                            pass
                self._record_operation(True, (time.time() - start_time) * 1000)
                return result

            # Memory fallback
            result = {}
            current = time.time()
            for key in keys:
                if key in self._memory_store:
                    value, expire_time = self._memory_store[key]
                    if expire_time is None or current < expire_time:
                        result[key] = value
            self._record_operation(True, (time.time() - start_time) * 1000)
            return result
        except Exception as e:
            logger.error(f"Error in mget_blocks: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            return {}

    async def close(self) -> None:
        """关闭连接"""
        # 注意: 不关闭共享连接,因为可能有其他实例在使用
        self._client = None
        self._is_connected = False
        logger.debug("RedisShortTermStore closed (shared connection preserved)")

    @classmethod
    async def close_shared(cls) -> None:
        """
        关闭共享连接

        仅在应用关闭时调用
        """
        async with cls._get_loop_lock():
            if cls._shared_client is not None:
                try:
                    await cls._shared_client.close()
                    logger.info("Shared Redis connection closed")
                except Exception as e:
                    logger.error(f"Error closing shared Redis connection: {e}")
                finally:
                    cls._shared_client = None
                    cls._shared_connected = False
                    cls._shared_loop_id = None
                    cls._shared_lock_by_loop.clear()
