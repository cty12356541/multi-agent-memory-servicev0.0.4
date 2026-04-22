"""
Qdrant 向量存储

实现长期记忆的向量存储,支持语义搜索
"""

import logging
import time
import uuid
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
import asyncio

from memory_service.stores.base import BaseVectorStore, HealthCheckResult
from memory_service.core.exceptions import BackendUnavailableError


logger = logging.getLogger(__name__)


class QdrantVectorStore(BaseVectorStore):
    """
    Qdrant 向量存储

    特性:
    - HNSW 索引(快速向量搜索)
    - 批量插入优化
    - 过滤支持(命名空间、时间范围)
    - 分数阈值过滤
    - 内存回退
    - 健康检查
    - 指标收集
    """

    # 类级别的共享客户端
    _shared_client = None
    _shared_connected = False
    _shared_lock = asyncio.Lock()

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)

        # Qdrant 配置
        self.host = config.get("host", "localhost")
        self.port = config.get("port", 6333)
        self.collection_name = config.get("collection_name", "memory_vectors")
        self.api_key = config.get("api_key")
        self.vector_size = int(config.get("vector_size", 1024))
        self.distance = config.get("distance", "Cosine")
        self.hnsw_config = config.get("hnsw_config", {})
        self.timeout = config.get("timeout", 30)

        # 内部状态
        self._client = None
        self._vectors: Dict[str, Dict[str, Any]] = {}  # {id: {vector, metadata}}
        self._collection_created = False

    async def _ensure_connection(self) -> None:
        """确保 Qdrant 连接已建立"""
        if self._is_connected:
            return

        async with self._shared_lock:
            # 双重检查
            if self._is_connected:
                return

            try:
                from qdrant_client import QdrantClient
                from qdrant_client import AsyncQdrantClient

                # 如果共享连接不存在或未连接,创建新连接
                if (
                    not QdrantVectorStore._shared_connected
                    or QdrantVectorStore._shared_client is None
                ):
                    # 使用异步客户端 (explicitly disable HTTPS and version check)
                    kwargs = dict(
                        host=self.host,
                        port=self.port,
                        timeout=self.timeout,
                        https=False,
                        check_compatibility=False,
                    )
                    if self.api_key:
                        kwargs["api_key"] = self.api_key
                    QdrantVectorStore._shared_client = AsyncQdrantClient(**kwargs)

                    # 测试连接
                    collections = await QdrantVectorStore._shared_client.get_collections()
                    QdrantVectorStore._shared_connected = True

                    logger.info(f"Connected to Qdrant at {self.host}:{self.port}")

                    # Set client BEFORE ensure_collection so it can use self._client
                    self._client = QdrantVectorStore._shared_client

                    # 创建 collection(如果不存在)
                    await self._ensure_collection()

                self._client = QdrantVectorStore._shared_client
                self._is_connected = True

            except Exception as e:
                logger.warning(f"Qdrant connection failed: {e}, using in-memory fallback")
                self._metrics.connection_errors += 1
                self._is_connected = True
                self._client = None
                # Reset shared state so next attempt starts fresh
                QdrantVectorStore._shared_connected = False
                QdrantVectorStore._shared_client = None

    async def _ensure_collection(self) -> None:
        """确保 collection 已创建"""
        if self._collection_created:
            return

        try:
            from qdrant_client.models import Distance, VectorParams, CreateCollection

            collections = await self._client.get_collections()
            existing = [c.name for c in collections.collections]

            if self.collection_name not in existing:
                await self._client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=VectorParams(
                        size=self.vector_size,
                        distance=Distance.COSINE if self.distance == "Cosine" else Distance.EUCLID,
                        hnsw_config=self.hnsw_config,
                    ),
                )
                logger.info(f"Created Qdrant collection: {self.collection_name}")

            self._collection_created = True

        except Exception as e:
            logger.error(f"Failed to ensure collection: {e}")
            raise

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
                details={"vector_count": len(self._vectors)},
            )

        try:
            await self._client.get_collections()
            latency_ms = (time.time() - start_time) * 1000

            # 获取 collection 信息
            try:
                collection_info = await self._client.get_collection(self.collection_name)
                vectors_count = (
                    collection_info.points_count if collection_info.points_count is not None else 0
                )
                indexed_vectors = collection_info.indexed_vectors_count
            except Exception:
                vectors_count = 0
                indexed_vectors = 0

            return HealthCheckResult(
                healthy=True,
                latency_ms=latency_ms,
                message="OK",
                details={
                    "host": f"{self.host}:{self.port}",
                    "collection": self.collection_name,
                    "vectors_count": vectors_count,
                    "indexed_vectors": indexed_vectors,
                    "vector_size": self.vector_size,
                },
            )

        except Exception as e:
            return HealthCheckResult(
                healthy=False,
                latency_ms=(time.time() - start_time) * 1000,
                message=f"Health check failed: {e}",
                details={"fallback": "using in-memory"},
            )

    @staticmethod
    def _to_uuid(vector_id: str) -> str:
        """Convert arbitrary string ID to a valid UUID v5 for Qdrant (requires uint or UUID)."""
        import uuid as _uuid
        return str(_uuid.uuid5(_uuid.NAMESPACE_DNS, vector_id))

    async def insert(self, vector_id: str, vector: List[float], metadata: Dict[str, Any]) -> bool:
        """
        插入向量

        Args:
            vector_id: 向量唯一标识 (will be converted to UUID for Qdrant compatibility)
            vector: 向量数据
            metadata: 元数据

        Returns:
            bool: 是否成功
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            from qdrant_client.models import PointStruct

            if self._client is not None:
                qdrant_id = self._to_uuid(vector_id)
                payload = {**metadata, "_original_id": vector_id}
                point = PointStruct(
                    id=qdrant_id,
                    vector=vector,
                    payload=payload,
                )

                await self._client.upsert(
                    collection_name=self.collection_name,
                    points=[point],
                )

                self._record_operation(True, (time.time() - start_time) * 1000)
                return True

            # 内存回退
            self._vectors[vector_id] = {
                "vector": vector,
                "metadata": metadata,
            }
            self._record_operation(True, (time.time() - start_time) * 1000)
            return True

        except Exception as e:
            logger.error(f"Error inserting vector {vector_id}: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to insert to Qdrant: {e}")

    async def search(
        self,
        query_vector: List[float],
        limit: int = 10,
        filters: Optional[Dict[str, Any]] = None,
        score_threshold: Optional[float] = None,
    ) -> List[Dict[str, Any]]:
        """
        向量搜索

        Args:
            query_vector: 查询向量
            limit: 返回数量
            filters: 过滤条件
            score_threshold: 相似度阈值

        Returns:
            List[Dict]: 搜索结果
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            if self._client is not None:
                from qdrant_client.models import Filter, FieldCondition, MatchValue

                # 构建过滤条件
                query_filter = None
                if filters:
                    conditions = []
                    for key, value in filters.items():
                        if key == "namespace":
                            conditions.append(
                                FieldCondition(key="namespace", match=MatchValue(value=value))
                            )
                        elif key == "agent_id":
                            conditions.append(
                                FieldCondition(key="agent_id", match=MatchValue(value=value))
                            )
                        elif key == "visibility":
                            conditions.append(
                                FieldCondition(key="visibility", match=MatchValue(value=value))
                            )
                        elif key == "keywords" and isinstance(value, list) and value:
                            # 混合检索：任一关键词匹配即可提升召回精度
                            try:
                                from qdrant_client.models import MatchAny
                                conditions.append(
                                    FieldCondition(key="keywords", match=MatchAny(any=value))
                                )
                            except ImportError:
                                pass
                        elif key == "entities" and isinstance(value, list) and value:
                            # 混合检索：实体匹配
                            try:
                                from qdrant_client.models import MatchAny
                                conditions.append(
                                    FieldCondition(key="entities", match=MatchAny(any=value))
                                )
                            except ImportError:
                                pass

                    if conditions:
                        query_filter = Filter(must=conditions)

                # 执行搜索
                results = await self._client.query_points(
                    collection_name=self.collection_name,
                    query=query_vector,
                    query_filter=query_filter,
                    limit=limit,
                    score_threshold=score_threshold,
                )

                # 格式化结果
                formatted_results = []
                for result in results.points:
                    formatted_results.append(
                        {
                            "id": result.id,
                            "score": result.score,
                            "metadata": result.payload,
                        }
                    )

                    # 应用分数阈值(如果 Qdrant 不支持)
                    if score_threshold and result.score < score_threshold:
                        break

                self._record_operation(True, (time.time() - start_time) * 1000)
                return formatted_results

            # 内存回退 - 简单的余弦相似度
            import numpy as np

            query_vec = np.array(query_vector)
            results_with_scores = []

            for vec_id, data in self._vectors.items():
                # 应用过滤条件
                if filters:
                    metadata = data["metadata"]
                    if "namespace" in filters and metadata.get("namespace") != filters["namespace"]:
                        continue
                    if "agent_id" in filters and metadata.get("agent_id") != filters["agent_id"]:
                        continue
                    if (
                        "visibility" in filters
                        and metadata.get("visibility") != filters["visibility"]
                    ):
                        continue

                # 计算余弦相似度
                vec = np.array(data["vector"])
                similarity = np.dot(query_vec, vec) / (
                    np.linalg.norm(query_vec) * np.linalg.norm(vec)
                )

                if score_threshold is None or similarity >= score_threshold:
                    results_with_scores.append(
                        {
                            "id": vec_id,
                            "score": float(similarity),
                            "metadata": data["metadata"],
                        }
                    )

            # 按分数降序排序
            results_with_scores.sort(key=lambda x: x["score"], reverse=True)

            self._record_operation(True, (time.time() - start_time) * 1000)
            return results_with_scores[:limit]

        except Exception as e:
            logger.error(f"Error searching vectors: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to search Qdrant: {e}")

    async def delete(self, vector_id: str) -> bool:
        """
        删除向量

        Args:
            vector_id: 向量 ID

        Returns:
            bool: 是否成功
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            if self._client is not None:
                from qdrant_client.models import PointIdsList

                await self._client.delete(
                    collection_name=self.collection_name,
                    points_selector=PointIdsList(points=[vector_id]),
                )

                self._record_operation(True, (time.time() - start_time) * 1000)
                return True

            # 内存回退
            if vector_id in self._vectors:
                del self._vectors[vector_id]
                self._record_operation(True, (time.time() - start_time) * 1000)
                return True

            self._record_operation(True, (time.time() - start_time) * 1000)
            return False

        except Exception as e:
            logger.error(f"Error deleting vector {vector_id}: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to delete from Qdrant: {e}")

    async def batch_insert(self, vectors: List[Dict[str, Any]]) -> int:
        """
        批量插入向量

        Args:
            vectors: 向量列表,每个包含 id, vector, metadata

        Returns:
            int: 成功插入的数量
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            from qdrant_client.models import PointStruct

            if self._client is not None:
                points = [
                    PointStruct(
                        id=v["id"],
                        vector=v["vector"],
                        payload=v.get("metadata", {}),
                    )
                    for v in vectors
                ]

                await self._client.upsert(
                    collection_name=self.collection_name,
                    points=points,
                )

                self._record_operation(True, (time.time() - start_time) * 1000)
                return len(points)

            # 内存回退
            for v in vectors:
                self._vectors[v["id"]] = {
                    "vector": v["vector"],
                    "metadata": v.get("metadata", {}),
                }

            self._record_operation(True, (time.time() - start_time) * 1000)
            return len(vectors)

        except Exception as e:
            logger.error(f"Error in batch insert: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to batch insert to Qdrant: {e}")

    async def get_by_id(self, vector_id: str) -> Optional[Dict[str, Any]]:
        """
        根据 ID 获取向量

        Args:
            vector_id: 向量 ID

        Returns:
            Optional[Dict]: 向量数据,不存在则返回 None
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            if self._client is not None:
                from qdrant_client.models import PointIdsList

                results = await self._client.retrieve(
                    collection_name=self.collection_name,
                    ids=[vector_id],
                )

                if results:
                    self._record_operation(True, (time.time() - start_time) * 1000)
                    return {
                        "id": results[0].id,
                        "vector": results[0].vector,
                        "metadata": results[0].payload,
                    }

            # 内存回退
            if vector_id in self._vectors:
                self._record_operation(True, (time.time() - start_time) * 1000)
                return {
                    "id": vector_id,
                    "vector": self._vectors[vector_id]["vector"],
                    "metadata": self._vectors[vector_id]["metadata"],
                }

            self._record_operation(True, (time.time() - start_time) * 1000)
            return None

        except Exception as e:
            logger.error(f"Error getting vector {vector_id}: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to get vector from Qdrant: {e}")

    async def count(self) -> int:
        """
        统计向量数量

        Returns:
            int: 向量总数
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            if self._client is not None:
                collection_info = await self._client.get_collection(self.collection_name)
                count = (
                    collection_info.points_count if collection_info.points_count is not None else 0
                )
                self._record_operation(True, (time.time() - start_time) * 1000)
                return count

            # 内存回退
            self._record_operation(True, (time.time() - start_time) * 1000)
            return len(self._vectors)

        except Exception as e:
            logger.error(f"Error counting vectors: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to count vectors: {e}")

    async def close(self) -> None:
        """关闭连接"""
        # 注意: 不关闭共享客户端
        self._client = None
        self._is_connected = False
        logger.debug("QdrantVectorStore closed (shared client preserved)")

    @classmethod
    async def close_shared(cls) -> None:
        """
        关闭共享客户端

        仅在应用关闭时调用
        """
        async with cls._shared_lock:
            if cls._shared_client is not None:
                try:
                    await cls._shared_client.close()
                    logger.info("Shared Qdrant client closed")
                except Exception as e:
                    logger.error(f"Error closing shared Qdrant client: {e}")
                finally:
                    cls._shared_client = None
                    cls._shared_connected = False
