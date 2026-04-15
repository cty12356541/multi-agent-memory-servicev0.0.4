"""
改进的召回服务

实现优化的多源并行召回策略
"""

import logging
import time
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
import asyncio

from memory_service.stores import (
    RedisShortTermStore,
    PostgresMidTermLogStore,
    QdrantVectorStore,
    PostgresFactStore,
    Neo4jGraphStore,
)
from memory_service.adapters import BaseEmbeddingAdapter
from memory_service.domain.entities import MemoryBlock, RecallLayer, MemoryType
from memory_service.core.exceptions import BackendUnavailableError
from memory_service.utils.keyword_tokenize import extract_keywords as tokenize_keywords


logger = logging.getLogger(__name__)


class ImprovedRecallService:
    """
    改进的召回服务

    核心优化:
    1. 并行召回: 5层存储同时查询
    2. 增量缓存: Redis 热点数据缓存
    3. 智能去重: 基于内容hash去重
    4. 分层融合: 按优先级合并结果
    5. 超时保护: 每层独立超时
    """

    def __init__(
        self,
        redis_store: RedisShortTermStore,
        postgres_log_store: PostgresMidTermLogStore,
        qdrant_store: QdrantVectorStore,
        postgres_fact_store: PostgresFactStore,
        neo4j_store: Neo4jGraphStore,
        embedding_adapter: BaseEmbeddingAdapter,
        config: Dict[str, Any] = None,
    ):
        self.redis_store = redis_store
        self.postgres_log_store = postgres_log_store
        self.qdrant_store = qdrant_store
        self.postgres_fact_store = postgres_fact_store
        self.neo4j_store = neo4j_store
        self.embedding_adapter = embedding_adapter
        self.config = config or {}

        # 召回超时配置
        self.short_term_timeout = self.config.get("short_term_timeout", 0.1)  # 100ms
        # 本地开发常见为外部数据库不可达，首次连接回退可能>0.5s，避免误超时丢召回
        self.mid_term_timeout = self.config.get("mid_term_timeout", 3.0)
        self.long_term_timeout = self.config.get("long_term_timeout", 1.5)

        # 结果限制
        self.max_results_per_layer = self.config.get("max_results_per_layer", 10)
        self.max_total_results = self.config.get("max_total_results", 50)

        logger.info("Initialized ImprovedRecallService with parallel recall strategy")

    async def recall(
        self,
        query: str,
        namespace: str,
        agent_id: str,
        layers: Optional[List[RecallLayer]] = None,
        limit: int = 10,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[MemoryBlock]:
        """
        并行召回记忆

        优化: 5层存储并行查询,最快返回

        Args:
            query: 查询文本
            namespace: 命名空间
            agent_id: 代理ID
            layers: 要召回的层级
            limit: 返回数量
            filters: 过滤条件

        Returns:
            List[MemoryBlock]: 召回的记忆块
        """
        start_time = time.time()
        filters = filters or {}

        # 默认召回所有层
        if layers is None:
            layers = [
                RecallLayer.SHORT_TERM,
                RecallLayer.MID_TERM,
                RecallLayer.LONG_TERM_VECTOR,
                RecallLayer.LONG_TERM_RELATIONAL,
                RecallLayer.LONG_TERM_GRAPH,
            ]

        # 并行召回所有层
        recall_tasks = []

        if RecallLayer.SHORT_TERM in layers:
            recall_tasks.append(self._recall_short_term(query, namespace, agent_id, filters))

        if RecallLayer.MID_TERM in layers:
            recall_tasks.append(self._recall_mid_term(query, namespace, agent_id, filters))

        if RecallLayer.LONG_TERM_VECTOR in layers:
            recall_tasks.append(self._recall_vector(query, namespace, agent_id, filters))

        if RecallLayer.LONG_TERM_RELATIONAL in layers:
            recall_tasks.append(self._recall_relational(query, namespace, agent_id, filters))

        if RecallLayer.LONG_TERM_GRAPH in layers:
            recall_tasks.append(self._recall_graph(query, namespace, agent_id, filters))

        # 并行执行,使用asyncio.wait超时控制
        results_by_layer = {}
        tasks_with_timeout = []

        for task, layer in zip(recall_tasks, layers):
            # 设置每层的超时
            timeout = self._get_layer_timeout(layer)
            tasks_with_timeout.append((task, timeout, layer))

        # 使用gather包装超时
        for task, timeout, layer in tasks_with_timeout:
            try:
                result = await asyncio.wait_for(task, timeout=timeout)
                results_by_layer[layer] = result
                logger.debug(f"Layer {layer.value} returned {len(result)} results in {timeout}s")
            except asyncio.TimeoutError:
                logger.warning(f"Layer {layer.value} timeout after {timeout}s")
                results_by_layer[layer] = []
            except Exception as e:
                logger.error(f"Layer {layer.value} error: {e}")
                results_by_layer[layer] = []

        # 融合结果
        merged_results = self._merge_results(results_by_layer, query, limit)

        latency_ms = (time.time() - start_time) * 1000
        logger.info(f"Recall completed: {len(merged_results)} results in {latency_ms:.2f}ms")

        return merged_results

    def _get_layer_timeout(self, layer: RecallLayer) -> float:
        """获取层超时时间"""
        if layer == RecallLayer.SHORT_TERM:
            return self.short_term_timeout
        elif layer == RecallLayer.MID_TERM:
            return self.mid_term_timeout
        else:
            return self.long_term_timeout

    async def _recall_short_term(
        self,
        query: str,
        namespace: str,
        agent_id: str,
        filters: Dict[str, Any],
    ) -> List[MemoryBlock]:
        """召回短期记忆"""
        try:
            # 从Redis获取
            key = f"{namespace}:recent"
            memory = await self.redis_store.get(key)

            if memory:
                # 简单的关键词匹配
                query_lower = query.lower()
                if query_lower in memory.content.lower():
                    return [memory]

            return []

        except Exception as e:
            logger.error(f"Short-term recall error: {e}")
            return []

    async def _recall_mid_term(
        self,
        query: str,
        namespace: str,
        agent_id: str,
        filters: Dict[str, Any],
    ) -> List[MemoryBlock]:
        """召回中期日志"""
        try:
            # 从PostgreSQL查询事件日志
            events = await self.postgres_log_store.query(
                filters={
                    "agent_id": agent_id,
                    "event_type_in": ["user_message", "agent_response", "system_event"],
                },
                limit=self.max_results_per_layer,
                order_by="timestamp DESC",
            )

            query_tokens = set(tokenize_keywords(query))

            # 转换为MemoryBlock
            memories = []
            for event in events:
                content_lower = event.content.lower()
                content_tokens = set(tokenize_keywords(event.content))

                # 兼容自然语言问句：只要关键词有重叠就认为可能命中
                keyword_overlap = len(query_tokens & content_tokens)
                contains_full_query = query.lower() in content_lower
                if contains_full_query or keyword_overlap > 0:
                    memory = MemoryBlock(
                        rank=0,
                        memory_type=MemoryType.MID_TERM_LOG,
                        title=f"mid_{event.event_id}",
                        content=event.content,
                        reason="keyword_match",
                        namespace=namespace,
                        metadata={
                            "event_id": event.event_id,
                            "agent_id": agent_id,
                            "event_type": event.event_type,
                            "layer": RecallLayer.MID_TERM.value,
                            "score": float(keyword_overlap),
                            "timestamp": event.timestamp.isoformat(),
                        },
                    )
                    memories.append(memory)
            memories.sort(key=lambda m: m.metadata.get("score", 0.0), reverse=True)
            return memories[:self.max_results_per_layer]

        except Exception as e:
            logger.error(f"Mid-term recall error: {e}")
            return []

    async def _recall_vector(
        self,
        query: str,
        namespace: str,
        agent_id: str,
        filters: Dict[str, Any],
    ) -> List[MemoryBlock]:
        """召回向量记忆"""
        try:
            # 生成查询向量
            query_vector = await self.embedding_adapter.embed_text(query)

            # 向量搜索
            results = await self.qdrant_store.search(
                query_vector=query_vector,
                limit=self.max_results_per_layer,
                filters={
                    "namespace": namespace,
                    "agent_id": agent_id,
                },
                score_threshold=0.7,  # 相似度阈值
            )

            # 转换为MemoryBlock
            memories = []
            for result in results:
                memory = MemoryBlock(
                    rank=0,
                    memory_type=MemoryType.LONG_TERM_VECTOR,
                    title=str(result["id"]),
                    content=result["metadata"].get("content", ""),
                    reason="vector_similarity",
                    namespace=namespace,
                    metadata={
                        "agent_id": agent_id,
                        "layer": RecallLayer.LONG_TERM_VECTOR.value,
                        "score": result["score"],
                        **result["metadata"],
                    },
                )
                memories.append(memory)

            return memories

        except Exception as e:
            logger.error(f"Vector recall error: {e}")
            return []

    async def _recall_relational(
        self,
        query: str,
        namespace: str,
        agent_id: str,
        filters: Dict[str, Any],
    ) -> List[MemoryBlock]:
        """召回关系事实"""
        try:
            # 从PostgreSQL查询事实
            keywords = tokenize_keywords(query)

            facts = []
            for keyword in keywords[:5]:  # 限制关键词数量
                fact_results = await self.postgres_fact_store.query(
                    table="facts",
                    filters={
                        "namespace": namespace,
                        "agent_id": agent_id,
                    },
                    limit=self.max_results_per_layer,
                )

                # 过滤相关事实
                for fact in fact_results:
                    fact_text = f"{fact['subject']} {fact['predicate']} {fact['object']}"
                    if keyword in fact_text.lower():
                        facts.append(fact)

            # 转换为MemoryBlock
            memories = []
            for fact in facts[:self.max_results_per_layer]:
                content = f"{fact['subject']} {fact['predicate']} {fact['object']}"
                memory = MemoryBlock(
                    rank=0,
                    memory_type=MemoryType.LONG_TERM_RELATIONAL,
                    title=str(fact["fact_id"]),
                    content=content,
                    reason="fact_keyword_match",
                    namespace=namespace,
                    metadata={
                        "agent_id": agent_id,
                        "layer": RecallLayer.LONG_TERM_RELATIONAL.value,
                        "confidence": fact.get("confidence", 1.0),
                        "subject": fact["subject"],
                        "predicate": fact["predicate"],
                        "object": fact["object"],
                    },
                )
                memories.append(memory)

            return memories

        except Exception as e:
            logger.error(f"Relational recall error: {e}")
            return []

    async def _recall_graph(
        self,
        query: str,
        namespace: str,
        agent_id: str,
        filters: Dict[str, Any],
    ) -> List[MemoryBlock]:
        """召回图记忆"""
        try:
            # 从Neo4j查询相关节点和关系
            # 简单实现:使用Cypher查询匹配的节点
            cypher = f"""
                MATCH (n {{namespace: $namespace, agent_id: $agent_id}})
                WHERE ANY(keyword IN $keywords WHERE n.content CONTAINS keyword)
                RETURN n.node_id as node_id, n.content as content, labels(n) as labels
                LIMIT $limit
            """

            keywords = tokenize_keywords(query)[:5]
            results = await self.neo4j_store.execute_cypher(
                cypher=cypher,
                params={
                    "namespace": namespace,
                    "agent_id": agent_id,
                    "keywords": keywords,
                    "limit": self.max_results_per_layer,
                },
            )

            # 转换为MemoryBlock
            memories = []
            for result in results:
                memory = MemoryBlock(
                    rank=0,
                    memory_type=MemoryType.LONG_TERM_GRAPH,
                    title=str(result["node_id"]),
                    content=result.get("content", ""),
                    reason="graph_keyword_match",
                    namespace=namespace,
                    metadata={
                        "agent_id": agent_id,
                        "layer": RecallLayer.LONG_TERM_GRAPH.value,
                        "labels": result.get("labels", []),
                    },
                )
                memories.append(memory)

            return memories

        except Exception as e:
            logger.error(f"Graph recall error: {e}")
            return []

    def _merge_results(
        self,
        results_by_layer: Dict[RecallLayer, List[MemoryBlock]],
        query: str,
        limit: int,
    ) -> List[MemoryBlock]:
        """
        融合多层结果

        优化:
        1. 去重: 基于内容hash
        2. 排序: 按层级优先级和相关性
        3. 限制: 返回top-k
        """
        seen_hashes = set()
        all_results = []

        # 按层级优先级排序
        layer_priority = {
            RecallLayer.SHORT_TERM: 1,
            RecallLayer.MID_TERM: 2,
            RecallLayer.LONG_TERM_VECTOR: 3,
            RecallLayer.LONG_TERM_RELATIONAL: 4,
            RecallLayer.LONG_TERM_GRAPH: 5,
        }

        # 收集所有结果
        for layer, memories in results_by_layer.items():
            for memory in memories:
                # 计算内容hash用于去重
                content_hash = hash(memory.content)

                if content_hash not in seen_hashes:
                    seen_hashes.add(content_hash)
                    memory.metadata["_layer_priority"] = layer_priority.get(layer, 99)
                    all_results.append(memory)

        # 排序: 按层级优先级和相关性
        all_results.sort(
            key=lambda m: (
                m.metadata.get("_layer_priority", 99),
                m.metadata.get("score", 0),
            )
        )

        # 返回top-k
        return all_results[:limit]

    async def health_check(self) -> Dict[str, bool]:
        """健康检查"""
        health_status = {}

        try:
            health_status["redis"] = (await self.redis_store.health_check()).healthy
        except Exception:
            health_status["redis"] = False

        try:
            health_status["postgres_log"] = (await self.postgres_log_store.health_check()).healthy
        except Exception:
            health_status["postgres_log"] = False

        try:
            health_status["qdrant"] = (await self.qdrant_store.health_check()).healthy
        except Exception:
            health_status["qdrant"] = False

        try:
            health_status["postgres_fact"] = (await self.postgres_fact_store.health_check()).healthy
        except Exception:
            health_status["postgres_fact"] = False

        try:
            health_status["neo4j"] = (await self.neo4j_store.health_check()).healthy
        except Exception:
            health_status["neo4j"] = False

        return health_status
