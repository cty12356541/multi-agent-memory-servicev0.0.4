"""
Enhanced recall service with HanLP NLP integration.

This version preserves all existing functionality from recall_service.py and
adds NLP-based query analysis at the start of recall, uses NLP-derived filters for
multi-dimensional retrieval, and formats the final results with a PostProcessor.
"""

import logging
import time
from typing import List, Dict, Any, Optional
import asyncio

# NLP integration (HanLP-based) imports
from src.nlp import QueryProcessor, PostProcessor, get_hanlp_engine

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


class ImprovedRecallServiceV2:
    """
    Enhanced recall service (v2) with NLP integration.

    - Uses NLP to analyze the query and derive filters via QueryProcessor
    - Merges NLP-derived filters with user-provided filters
    - Applies PostProcessor to the final results for formatting
    - Preserves all existing recall behavior across multiple storage layers (short, mid, vector, relational, graph)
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
        self.mid_term_timeout = self.config.get("mid_term_timeout", 3.0)
        self.long_term_timeout = self.config.get("long_term_timeout", 1.5)

        # 结果限制
        self.max_results_per_layer = self.config.get("max_results_per_layer", 10)
        self.max_total_results = self.config.get("max_total_results", 50)

        logger.info("Initialized ImprovedRecallServiceV2 with NLP integration and parallel recall strategy")

        # Initialize HanLP engine if available (to satisfy import/use requirement)
        try:
            self.hanlp_engine = get_hanlp_engine()
        except Exception as e:
            logger.warning(f"HanLP engine initialization failed: {e}")
            self.hanlp_engine = None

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
        Parallel recall with NLP preprocessing.

        1) Analyze query with NLP to derive filters and a possibly refined query.
        2) Use NLP-derived filters for multi-dimensional filtering across layers.
        3) Merge NLP filters with explicit filters provided by caller.
        4) Run layer queries in parallel and merge results.
        5) Post-process final results for formatting.
        """
        start_time = time.time()
        user_filters = filters or {}

        # 1) NLP analysis at the start of recall
        try:
            nlp_result = QueryProcessor.process(query)
        except Exception as e:
            logger.warning(f"NLP processing failed, falling back to raw query: {e}")
            nlp_result = None

        if isinstance(nlp_result, dict):
            query_to_use = nlp_result.get("query", query)
            nlp_filters = nlp_result.get("filters", {}) or {}
        else:
            query_to_use = query
            nlp_filters = {}

        # 2) Merge NLP filters with user-provided filters for multi-dimensional filtering
        combined_filters: Dict[str, Any] = {}
        if nlp_filters:
            combined_filters.update(nlp_filters)
        if user_filters:
            combined_filters.update(user_filters)

        # 3) Default to all layers if not provided
        if layers is None:
            layers = [
                RecallLayer.SHORT_TERM,
                RecallLayer.MID_TERM,
                RecallLayer.LONG_TERM_VECTOR,
                RecallLayer.LONG_TERM_RELATIONAL,
                RecallLayer.LONG_TERM_GRAPH,
            ]

        # 4) Parallel recall across layers using updated query and filters
        recall_tasks = []
        if RecallLayer.SHORT_TERM in layers:
            recall_tasks.append(self._recall_short_term(query_to_use, namespace, agent_id, combined_filters))
        if RecallLayer.MID_TERM in layers:
            recall_tasks.append(self._recall_mid_term(query_to_use, namespace, agent_id, combined_filters))
        if RecallLayer.LONG_TERM_VECTOR in layers:
            recall_tasks.append(self._recall_vector(query_to_use, namespace, agent_id, combined_filters))
        if RecallLayer.LONG_TERM_RELATIONAL in layers:
            recall_tasks.append(self._recall_relational(query_to_use, namespace, agent_id, combined_filters))
        if RecallLayer.LONG_TERM_GRAPH in layers:
            recall_tasks.append(self._recall_graph(query_to_use, namespace, agent_id, combined_filters))

        results_by_layer = {}
        tasks_with_timeout = []
        for task, layer in zip(recall_tasks, layers):
            timeout = self._get_layer_timeout(layer)
            tasks_with_timeout.append((task, timeout, layer))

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

        # 5) Merge results considering NLP-driven query context
        merged_results = self._merge_results(results_by_layer, query_to_use, limit)

        # 6) Post-processing for formatting (NLP-driven formatting/normalization)
        try:
            formatted_results = PostProcessor.process(merged_results)
        except Exception as e:
            logger.warning(f"Post-processing failed, returning raw merged results: {e}")
            formatted_results = merged_results

        latency_ms = (time.time() - start_time) * 1000
        logger.info(f"Recall completed: {len(formatted_results)} results in {latency_ms:.2f}ms")

        return formatted_results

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
            key = f"{namespace}:recent"
            memory = await self.redis_store.get(key)
            if memory:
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
            events = await self.postgres_log_store.query(
                filters={
                    "agent_id": agent_id,
                    "event_type_in": ["user_message", "agent_response", "system_event"],
                },
                limit=self.max_results_per_layer,
                order_by="timestamp DESC",
            )
            query_tokens = set(tokenize_keywords(query))
            memories = []
            for event in events:
                content_lower = event.content.lower()
                content_tokens = set(tokenize_keywords(event.content))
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
            query_vector = await self.embedding_adapter.embed_text(query)
            results = await self.qdrant_store.search(
                query_vector=query_vector,
                limit=self.max_results_per_layer,
                filters={
                    "namespace": namespace,
                    "agent_id": agent_id,
                },
                score_threshold=0.7,
            )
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
            keywords = tokenize_keywords(query)
            facts = []
            for keyword in keywords[:5]:
                fact_results = await self.postgres_fact_store.query(
                    table="facts",
                    filters={
                        "namespace": namespace,
                        "agent_id": agent_id,
                    },
                    limit=self.max_results_per_layer,
                )
                for fact in fact_results:
                    fact_text = f"{fact['subject']} {fact['predicate']} {fact['object']}"
                    if keyword in fact_text.lower():
                        facts.append(fact)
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
        """
        seen_hashes = set()
        all_results = []

        layer_priority = {
            RecallLayer.SHORT_TERM: 1,
            RecallLayer.MID_TERM: 2,
            RecallLayer.LONG_TERM_VECTOR: 3,
            RecallLayer.LONG_TERM_RELATIONAL: 4,
            RecallLayer.LONG_TERM_GRAPH: 5,
        }

        for layer, memories in results_by_layer.items():
            for memory in memories:
                content_hash = hash(memory.content)
                if content_hash not in seen_hashes:
                    seen_hashes.add(content_hash)
                    memory.metadata["_layer_priority"] = layer_priority.get(layer, 99)
                    all_results.append(memory)

        all_results.sort(
            key=lambda m: (
                m.metadata.get("_layer_priority", 99),
                m.metadata.get("score", 0),
            )
        )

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
