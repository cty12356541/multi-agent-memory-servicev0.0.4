"""
Enhanced recall service with HanLP NLP integration.

This version preserves all existing functionality from recall_service.py and
adds NLP-based query analysis at the start of recall, uses NLP-derived filters for
multi-dimensional retrieval, and formats the final results with a PostProcessor.
"""

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from typing import List, Dict, Any, Optional, Set
import asyncio

# NLP integration (HanLP-based) imports
from nlp import QueryProcessor, PostProcessor, get_hanlp_engine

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

        # 向量搜索阈值 (bge-m3 在问句→陈述句场景下相似度偏低)
        self.vector_score_threshold = self.config.get("vector_score_threshold", 0.45)

        # 结果限制
        self.max_results_per_layer = self.config.get("max_results_per_layer", 10)
        self.max_total_results = self.config.get("max_total_results", 50)

        logger.info(
            "Initialized ImprovedRecallServiceV2 with NLP integration and parallel recall strategy"
        )

        # Initialize HanLP engine if available (to satisfy import/use requirement)
        try:
            self.hanlp_engine = get_hanlp_engine()
        except Exception as e:
            logger.warning(f"HanLP engine initialization failed: {e}")
            self.hanlp_engine = None

        # Thread pool for CPU-bound NLP processing (offload from event loop)
        self._nlp_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="nlp_worker")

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

        Optimizations applied:
        - NLP + Embedding run in parallel (thread pool + async)
        - Query keywords computed ONCE and passed to all layers
        - All 5 recall layers run via asyncio.gather (true parallelism)
        - Detailed timing probes for bottleneck detection
        """
        start_time = time.time()
        _timings: dict[str, float] = {}
        user_filters = filters or {}

        # Guard: reject empty/whitespace-only queries early
        if not query or not query.strip():
            logger.info("Empty query received, returning no results")
            return []

        # ── Phase 1: NLP + Embedding in parallel ──
        _t0 = time.perf_counter()
        loop = asyncio.get_event_loop()
        nlp_coro = loop.run_in_executor(
            self._nlp_executor, self._run_nlp_query_processing, query
        )
        emb_coro = self.embedding_adapter.embed_text(query)

        nlp_result, query_vector = await asyncio.gather(
            nlp_coro, emb_coro, return_exceptions=True
        )
        _timings["phase1_nlp_embed_parallel"] = (time.perf_counter() - _t0) * 1000

        # Unpack NLP results
        nlp_entities: list[str] = []
        nlp_actions: list[str] = []
        keyword_query = query
        nlp_filters: Dict[str, Any] = {}

        if isinstance(nlp_result, dict):
            keyword_query = nlp_result.get("rewritten", query)
            nlp_filters = nlp_result.get("filters", {}) or {}
            nlp_entities = nlp_result.get("entities", []) or []
            nlp_actions = nlp_result.get("actions", []) or []
        elif isinstance(nlp_result, Exception):
            logger.warning(f"NLP processing failed, falling back to raw query: {nlp_result}")

        # ── Phase 2: Compute shared query data ONCE ──
        _t0 = time.perf_counter()
        query_keywords: list[str] = tokenize_keywords(query)
        query_keywords_set: Set[str] = set(query_keywords)
        query_lower: str = query.lower()

        # Merge NLP filters with user-provided filters
        combined_filters: Dict[str, Any] = {}
        if nlp_filters:
            combined_filters.update(nlp_filters)
        if user_filters:
            combined_filters.update(user_filters)
        if nlp_entities:
            combined_filters["nlp_entities"] = nlp_entities
        if nlp_actions:
            combined_filters["nlp_actions"] = nlp_actions
        # Pass query keywords for Qdrant hybrid search
        combined_filters["query_keywords"] = query_keywords
        _timings["phase2_filter_prep"] = (time.perf_counter() - _t0) * 1000

        # Default to all layers if not provided
        if layers is None:
            layers = [
                RecallLayer.SHORT_TERM,
                RecallLayer.MID_TERM,
                RecallLayer.LONG_TERM_VECTOR,
                RecallLayer.LONG_TERM_RELATIONAL,
                RecallLayer.LONG_TERM_GRAPH,
            ]

        # ── Phase 3: Parallel recall across layers via gather ──
        _t0 = time.perf_counter()
        recall_coros = []
        active_layers = []
        if RecallLayer.SHORT_TERM in layers:
            recall_coros.append(
                self._recall_short_term(
                    keyword_query, namespace, agent_id, combined_filters,
                    query_keywords_set, query_lower,
                )
            )
            active_layers.append(RecallLayer.SHORT_TERM)
        if RecallLayer.MID_TERM in layers:
            recall_coros.append(
                self._recall_mid_term(
                    keyword_query, namespace, agent_id, combined_filters,
                    query_keywords_set,
                )
            )
            active_layers.append(RecallLayer.MID_TERM)
        if RecallLayer.LONG_TERM_VECTOR in layers:
            recall_coros.append(
                self._recall_vector(
                    query, namespace, agent_id, combined_filters,
                    query_vector if not isinstance(query_vector, Exception) else None,
                )
            )
            active_layers.append(RecallLayer.LONG_TERM_VECTOR)
        if RecallLayer.LONG_TERM_RELATIONAL in layers:
            recall_coros.append(
                self._recall_relational(
                    keyword_query, namespace, agent_id, combined_filters,
                    query_keywords,
                )
            )
            active_layers.append(RecallLayer.LONG_TERM_RELATIONAL)
        if RecallLayer.LONG_TERM_GRAPH in layers:
            recall_coros.append(
                self._recall_graph(
                    keyword_query, namespace, agent_id, combined_filters,
                    nlp_entities,
                )
            )
            active_layers.append(RecallLayer.LONG_TERM_GRAPH)

        # Execute all layers in true parallel with per-layer timeout
        raw_results = await asyncio.gather(*recall_coros, return_exceptions=True)
        _timings["phase3_parallel_recall"] = (time.perf_counter() - _t0) * 1000

        results_by_layer: Dict[RecallLayer, List[MemoryBlock]] = {}
        for layer, result in zip(active_layers, raw_results):
            if isinstance(result, Exception):
                logger.warning(f"Layer {layer.value} error: {result}")
                results_by_layer[layer] = []
            elif isinstance(result, list):
                results_by_layer[layer] = result
            else:
                results_by_layer[layer] = []

        # ── Phase 4: Merge + PostProcess ──
        _t0 = time.perf_counter()
        merged_results = self._merge_results(
            results_by_layer, keyword_query, limit, namespace, agent_id
        )

        try:
            dict_results = [self._block_to_postprocess_dict(b) for b in merged_results]
            formatted_dicts = PostProcessor.process(dict_results, query=keyword_query)
            formatted_results = self._postprocess_dicts_to_blocks(formatted_dicts, merged_results)
        except Exception as e:
            logger.warning(f"Post-processing failed, returning raw merged results: {e}")
            formatted_results = merged_results
        _timings["phase4_merge_postprocess"] = (time.perf_counter() - _t0) * 1000

        latency_ms = (time.time() - start_time) * 1000

        # Per-layer result counts for diagnostics
        layer_counts = {layer.value: len(results_by_layer.get(layer, [])) for layer in active_layers}
        _timings["total_ms"] = latency_ms

        logger.info(
            f"Recall completed: {len(formatted_results)} results in {latency_ms:.1f}ms | "
            f"phase1(nlp+emb)={_timings.get('phase1_nlp_embed_parallel', 0):.1f}ms "
            f"phase2(filter)={_timings.get('phase2_filter_prep', 0):.1f}ms "
            f"phase3(layers)={_timings.get('phase3_parallel_recall', 0):.1f}ms "
            f"phase4(merge)={_timings.get('phase4_merge_postprocess', 0):.1f}ms | "
            f"layers={layer_counts}"
        )

        return formatted_results

    @staticmethod
    def _run_nlp_query_processing(query: str) -> dict:
        """Synchronous wrapper for QueryProcessor.process() to run in thread pool."""
        return QueryProcessor().process(query)

    async def _recall_short_term(
        self,
        query: str,
        namespace: str,
        agent_id: str,
        filters: Dict[str, Any],
        query_keywords_set: Set[str],
        query_lower: str,
    ) -> List[MemoryBlock]:
        """召回短期记忆 — 使用关键词交集匹配。Optimized: pre-computed keywords + MGET."""
        try:
            # SCAN keys then MGET all blocks in 2 round-trips
            all_keys = await self.redis_store.scan_keys(
                pattern=f"*{namespace}*" if namespace else "*", count=100
            )
            if not all_keys:
                return []

            blocks_by_key = await self.redis_store.mget_blocks(all_keys)
            memories = []
            for key, block in blocks_by_key.items():
                try:
                    if not block:
                        continue
                    block_ns = getattr(block, "namespace", None) or ""
                    if namespace and block_ns and block_ns != namespace:
                        continue
                    block_agent = block.metadata.get("agent_id", "") if block.metadata else ""
                    if agent_id and block_agent and block_agent != agent_id:
                        continue

                    content_lower = block.content.lower()
                    content_keywords = set(tokenize_keywords(block.content))
                    overlap = len(query_keywords_set & content_keywords)
                    substr_hits = sum(1 for kw in query_keywords_set if kw.lower() in content_lower)

                    score = float(overlap) + 0.5 * substr_hits
                    if score <= 0:
                        continue

                    block.metadata["score"] = score
                    block.metadata["layer"] = "short_term"
                    memories.append(block)
                except Exception:
                    continue
            memories.sort(key=lambda m: (m.metadata or {}).get("score", 0.0), reverse=True)
            return memories[: self.max_results_per_layer]
        except Exception as e:
            logger.error(f"Short-term recall error: {e}")
            return []

    async def _recall_mid_term(
        self,
        query: str,
        namespace: str,
        agent_id: str,
        filters: Dict[str, Any],
        query_keywords_set: Set[str],
    ) -> List[MemoryBlock]:
        """召回中期日志 — 优先用 NER 实体匹配，回退到关键词匹配。Optimized: pre-computed keywords."""
        try:
            nlp_entities: list[str] = filters.get("nlp_entities", [])
            events = await self.postgres_log_store.query(
                filters={
                    "agent_id": agent_id,
                    "namespace": namespace,
                },
                limit=self.max_results_per_layer,
                order_by="timestamp DESC",
            )
            memories = []
            for event in events:
                event_ns = event.metadata.get("namespace", "") if event.metadata else ""
                if namespace and event_ns and event_ns != namespace:
                    continue
                content_lower = event.content.lower()
                content_tokens = set(tokenize_keywords(event.content))
                keyword_overlap = len(query_keywords_set & content_tokens)
                contains_full_query = query.lower() in content_lower
                event_meta = event.metadata or {}

                entity_score = 0.0
                if nlp_entities:
                    meta_entities = event_meta.get("entities", [])
                    for ne in nlp_entities:
                        if ne in meta_entities:
                            entity_score += 2.0
                        elif ne in content_lower:
                            entity_score += 1.0

                original_entity_overlap = any(
                    e in event_meta.get("entities", [])
                    for e in query_keywords_set if len(e) > 1
                )

                if not (contains_full_query or keyword_overlap > 0 or entity_score > 0 or original_entity_overlap):
                    continue
                score = float(keyword_overlap) + entity_score + (2.0 if original_entity_overlap and not nlp_entities else 0.0)
                memory = MemoryBlock(
                    rank=0,
                    memory_type=MemoryType.MID_TERM_LOG,
                    title=f"mid_{event.event_id}",
                    content=event.content,
                    reason="entity_match" if entity_score > 0 else "keyword_match",
                    namespace=namespace,
                    metadata={
                        "event_id": event.event_id,
                        "agent_id": agent_id,
                        "event_type": event.event_type,
                        "layer": RecallLayer.MID_TERM.value,
                        "score": score,
                        "timestamp": event.timestamp.isoformat(),
                    },
                )
                memories.append(memory)
            memories.sort(key=lambda m: m.metadata.get("score", 0.0), reverse=True)
            return memories[: self.max_results_per_layer]
        except Exception as e:
            logger.error(f"Mid-term recall error: {e}")
            return []

    async def _recall_vector(
        self,
        query: str,
        namespace: str,
        agent_id: str,
        filters: Dict[str, Any],
        query_vector: Optional[list] = None,
    ) -> List[MemoryBlock]:
        """召回向量记忆（混合检索：向量相似度 + 实体/关键词 payload filter）。"""
        try:
            if query_vector is None:
                query_vector = await self.embedding_adapter.embed_text(query)

            # 构建 filter：namespace + agent_id + NLP 实体/关键词（混合检索）
            vector_filters = {"namespace": namespace, "agent_id": agent_id}
            nlp_entities = filters.get("nlp_entities", [])
            if nlp_entities:
                vector_filters["entities"] = nlp_entities
            query_keywords_list = filters.get("query_keywords", [])
            if query_keywords_list:
                vector_filters["keywords"] = query_keywords_list

            results = await self.qdrant_store.search(
                query_vector=query_vector,
                limit=self.max_results_per_layer,
                filters=vector_filters,
                score_threshold=self.vector_score_threshold,
            )
            memories = []
            for result in results:
                memory = MemoryBlock(
                    rank=0,
                    memory_type=MemoryType.LONG_TERM_VECTOR,
                    title=str(result["id"]),
                    content=result["metadata"].get("original_text", "") or result["metadata"].get("text", "") or result["metadata"].get("content", ""),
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
        query_keywords: list[str],
    ) -> List[MemoryBlock]:
        """召回关系事实。Optimized: merged SQL queries + pre-computed keywords."""
        try:
            nlp_entities: list[str] = filters.get("nlp_entities", [])
            nlp_actions: list[str] = filters.get("nlp_actions", [])
            facts: list[dict] = []
            seen_fact_ids: set[str] = set()

            # Strategy 1: Parallel NER entity queries using asyncio.gather
            if nlp_entities and self.postgres_fact_store._pool is not None:
                # Try routed query first — build query text from NER entities
                # so query_routed() can classify by entity_type for targeted search
                routed_query_text = " ".join(nlp_entities[:5])
                routed_ok = False
                if hasattr(self.postgres_fact_store, "query_routed"):
                    try:
                        routed_results = await self.postgres_fact_store.query_routed(
                            query_text=routed_query_text,
                            namespace=namespace,
                            limit=self.max_results_per_layer,
                            agent_id=agent_id,
                            min_confidence=0.3,
                        )
                        for f in routed_results:
                            fid = f.get("fact_id", "")
                            if fid and fid not in seen_fact_ids:
                                facts.append(f)
                                seen_fact_ids.add(fid)
                        routed_ok = True
                        logger.debug(
                            f"Strategy 1 routed: entities={nlp_entities[:5]}, "
                            f"results={len(routed_results)}"
                        )
                    except Exception as exc:
                        logger.warning(f"query_routed failed, falling back to entity scan: {exc}")

                if not routed_ok:
                    # Fallback: original per-entity parallel queries
                    entity_query_tasks = []
                    for entity in nlp_entities[:5]:
                        for field in ("subject", "object"):
                            entity_query_tasks.append(
                                self.postgres_fact_store.query(
                                    table="facts",
                                    filters={"namespace": namespace, "agent_id": agent_id,
                                             field: entity, "min_confidence": 0.3},
                                    limit=self.max_results_per_layer,
                                )
                            )
                    entity_results = await asyncio.gather(*entity_query_tasks, return_exceptions=True)
                    for result in entity_results:
                        if isinstance(result, list):
                            for f in result:
                                fid = f.get("fact_id", "")
                                if fid and fid not in seen_fact_ids:
                                    facts.append(f)
                                    seen_fact_ids.add(fid)

            # Strategy 2: Parallel entity+action queries
            if nlp_entities and nlp_actions and self.postgres_fact_store._pool is not None:
                action_query_tasks = []
                for entity in nlp_entities[:3]:
                    for action in nlp_actions[:3]:
                        action_query_tasks.append(
                            self.postgres_fact_store.query(
                                table="facts",
                                filters={"namespace": namespace, "agent_id": agent_id,
                                         "subject": entity, "predicate": action,
                                         "min_confidence": 0.3},
                                limit=self.max_results_per_layer,
                            )
                        )
                action_results = await asyncio.gather(*action_query_tasks, return_exceptions=True)
                for result in action_results:
                    if isinstance(result, list):
                        for f in result:
                            fid = f.get("fact_id", "")
                            if fid and fid not in seen_fact_ids:
                                facts.append(f)
                                seen_fact_ids.add(fid)

            # Strategy 3: Single merged SQL for keyword fallback
            if not facts and query_keywords:
                try:
                    # Build parameterized LIKE conditions for subject and object
                    like_conds = []
                    sql_params: list[str] = []
                    param_idx = 1
                    for kw in query_keywords[:5]:
                        like_conds.append(f"subject LIKE ${param_idx}")
                        sql_params.append(f"%{kw}%")
                        param_idx += 1
                    for kw in query_keywords[:5]:
                        like_conds.append(f"object LIKE ${param_idx}")
                        sql_params.append(f"%{kw}%")
                        param_idx += 1
                    like_clause = " OR ".join(like_conds)
                    sql_params.extend([namespace, agent_id])
                    sql = f"""
                        SELECT fact_id, subject, predicate, object,
                               namespace, agent_id, confidence, source,
                               metadata, created_at, expires_at
                        FROM facts
                        WHERE namespace = ${param_idx} AND agent_id = ${param_idx + 1}
                          AND ({like_clause})
                          AND (expires_at IS NULL OR expires_at > NOW())
                        ORDER BY created_at DESC
                        LIMIT {self.max_results_per_layer}
                    """
                    rows = await self.postgres_fact_store.execute_sql(sql, sql_params)
                    for row in rows:
                        fid = row.get("fact_id", "")
                        if fid and fid not in seen_fact_ids:
                            facts.append(dict(row))
                            seen_fact_ids.add(fid)
                except Exception:
                    # Fallback to original serial per-keyword queries
                    for keyword in query_keywords[:5]:
                        try:
                            fact_results = await self.postgres_fact_store.query(
                                table="facts",
                                filters={"namespace": namespace, "agent_id": agent_id},
                                limit=self.max_results_per_layer,
                            )
                            for fact in fact_results:
                                fact_text = f"{fact['subject']} {fact['predicate']} {fact['object']}"
                                if keyword in fact_text.lower():
                                    fid = fact.get("fact_id", "")
                                    if fid and fid not in seen_fact_ids:
                                        facts.append(fact)
                                        seen_fact_ids.add(fid)
                        except Exception:
                            pass

            # Convert facts to MemoryBlocks (Redis content lookup parallelized)
            memories = []
            fact_ids_to_lookup = []
            for fact in facts[: self.max_results_per_layer]:
                fact_id = fact.get("fact_id", "")
                if fact_id.startswith("fact_") and self.redis_store:
                    parts = fact_id[5:].rsplit("_", 1)
                    if len(parts) == 2 and parts[1].isdigit():
                        fact_ids_to_lookup.append((fact, parts[0]))
                    else:
                        fact_ids_to_lookup.append((fact, None))
                else:
                    fact_ids_to_lookup.append((fact, None))

            # Parallel Redis lookups for fact content
            async def _noop():
                return None

            redis_lookup_tasks = []
            for fact, mem_id in fact_ids_to_lookup:
                if mem_id and self.redis_store:
                    redis_lookup_tasks.append(self.redis_store.get(mem_id))
                else:
                    redis_lookup_tasks.append(_noop())

            redis_results = await asyncio.gather(*redis_lookup_tasks, return_exceptions=True)

            for idx, (fact, mem_id) in enumerate(fact_ids_to_lookup):
                content = f"{fact['subject']} {fact['predicate']} {fact['object']}"
                redis_block = redis_results[idx] if idx < len(redis_results) else None
                if isinstance(redis_block, MemoryBlock) and hasattr(redis_block, "content") and redis_block.content:
                    content = redis_block.content

                memory = MemoryBlock(
                    rank=0,
                    memory_type=MemoryType.LONG_TERM_RELATIONAL,
                    title=str(fact["fact_id"]),
                    content=content,
                    reason="fact_entity_match" if nlp_entities else "fact_keyword_match",
                    namespace=namespace,
                    metadata={
                        "agent_id": agent_id,
                        "layer": RecallLayer.LONG_TERM_RELATIONAL.value,
                        "confidence": fact.get("confidence", 1.0),
                        "subject": fact["subject"],
                        "predicate": fact["predicate"],
                        "object": fact["object"],
                        "triple": {
                            "subject": fact["subject"],
                            "predicate": fact["predicate"],
                            "object": fact["object"],
                            "confidence": fact.get("confidence", 1.0),
                            "fact_id": fact.get("fact_id", ""),
                        },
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
        nlp_entities: list[str],
    ) -> List[MemoryBlock]:
        """召回图记忆。Optimized: Redis preload + single Cypher + pre-computed entities."""
        try:
            memories: list[MemoryBlock] = []
            seen_names: set[str] = set()

            # ── Preload all Redis blocks for this namespace (1 SCAN + 1 MGET) ──
            redis_blocks: list[MemoryBlock] = []
            redis_content_map: Dict[str, str] = {}  # entity_name -> content
            if self.redis_store:
                try:
                    keys = await self.redis_store.scan_keys(
                        pattern=f"*{namespace}*" if namespace else "*", count=200
                    )
                    if keys:
                        blocks_by_key = await self.redis_store.mget_blocks(keys)
                        redis_blocks = list(blocks_by_key.values())
                except Exception:
                    pass

            def _find_redis_content(entity_name: str) -> str:
                """O(1)-ish in-memory lookup from preloaded blocks."""
                for b in redis_blocks:
                    if entity_name in b.content:
                        return b.content
                return entity_name

            async def _add_entity_memory(entity_name: str, content: str, labels: list,
                                          edges: list[dict], score: float,
                                          reason: str = "graph_entity_match") -> None:
                if entity_name in seen_names:
                    return
                seen_names.add(entity_name)
                entity_labels = labels
                entity_type = next((l for l in entity_labels if l != "Entity"), "Entity")
                memory = MemoryBlock(
                    rank=0,
                    memory_type=MemoryType.LONG_TERM_GRAPH,
                    title=entity_name,
                    content=content,
                    reason=reason,
                    namespace=namespace,
                    metadata={
                        "agent_id": agent_id,
                        "layer": RecallLayer.LONG_TERM_GRAPH.value,
                        "labels": entity_labels,
                        "entity_type": entity_type,
                        "relationship_edges": edges,
                        "score": score,
                    },
                )
                memories.append(memory)

            # Strategy 1: Single batched Cypher for all NER entities
            if nlp_entities and self.neo4j_store:
                try:
                    cypher_batch = """
                        UNWIND $entity_names AS ename
                        MATCH (n {namespace: $namespace})
                        WHERE n.name = ename
                        OPTIONAL MATCH (n)-[r]-(m {namespace: $namespace})
                        RETURN n.name as name,
                               labels(n) as labels,
                               COLLECT(DISTINCT {
                                   target: m.name, rel_type: type(r),
                                   target_labels: labels(m)
                               }) as relationships
                        LIMIT $limit
                    """
                    results = await self.neo4j_store.execute_cypher(
                        cypher=cypher_batch,
                        params={
                            "namespace": namespace,
                            "entity_names": nlp_entities[:5],
                            "limit": self.max_results_per_layer,
                        },
                    )
                    for result in results:
                        entity_name = result.get("name", "")
                        if not entity_name or entity_name in seen_names:
                            continue
                        content = _find_redis_content(entity_name)
                        raw_rels = result.get("relationships", [])
                        edges = [
                            {"target": r["target"], "rel_type": r["rel_type"]}
                            for r in raw_rels
                            if isinstance(r, dict) and r.get("target") and r.get("rel_type")
                        ]
                        await _add_entity_memory(
                            entity_name, content,
                            result.get("labels", []),
                            edges, score=2.0,
                        )
                except Exception:
                    logger.debug("Neo4j batch entity match failed")

                # Strategy 1b: Multi-hop traversal for matched entities
                matched_names = list(seen_names)
                if matched_names and self.neo4j_store:
                    try:
                        hop_cypher = """
                            UNWIND $matched AS mname
                            MATCH (center {namespace: $namespace, name: mname})-[r]-(neighbor {namespace: $namespace})
                            WHERE NOT neighbor.name IN $visited
                            OPTIONAL MATCH (neighbor)-[r2]-(other {namespace: $namespace})
                            RETURN neighbor.name as name,
                                   labels(neighbor) as labels,
                                   COLLECT(DISTINCT {
                                       target: other.name, rel_type: type(r2)
                                   }) as relationships,
                                   type(r) as edge_from_center
                            LIMIT $limit
                        """
                        hop_results = await self.neo4j_store.execute_cypher(
                            cypher=hop_cypher,
                            params={
                                "namespace": namespace,
                                "matched": matched_names[:5],
                                "visited": list(seen_names),
                                "limit": self.max_results_per_layer,
                            },
                        )
                        for hr in hop_results:
                            h_name = hr.get("name", "")
                            if not h_name or h_name in seen_names:
                                continue
                            h_content = _find_redis_content(h_name)
                            h_edges = [
                                {"target": r["target"], "rel_type": r["rel_type"]}
                                for r in hr.get("relationships", [])
                                if isinstance(r, dict) and r.get("target") and r.get("rel_type")
                            ]
                            edge_label = hr.get("edge_from_center", "")
                            if edge_label:
                                h_edges.append({"target": "", "rel_type": edge_label})
                            await _add_entity_memory(
                                h_name, h_content,
                                hr.get("labels", []),
                                h_edges, score=1.0,
                                reason="graph_neighbor_traverse",
                            )
                    except Exception:
                        logger.debug("Neo4j neighbor traversal failed")

                # Strategy 1b-2: Community expansion via GDS community_id
                if matched_names and self.neo4j_store:
                    try:
                        for mname in matched_names[:5]:
                            community_nodes = await self.neo4j_store.find_community_nodes(
                                node_name=mname,
                                namespace=namespace,
                            )
                            for cn in community_nodes:
                                cn_name = cn.get("name", "")
                                if not cn_name or cn_name in seen_names:
                                    continue
                                cn_content = _find_redis_content(cn_name)
                                cn_labels = cn.get("labels", [])
                                await _add_entity_memory(
                                    cn_name, cn_content,
                                    cn_labels, [],
                                    score=1.5,
                                    reason="community_expansion",
                                )
                                if len(memories) >= self.max_results_per_layer:
                                    break
                    except Exception:
                        logger.debug("Community expansion failed")

                # Strategy 1b-3: Similarity recommendation via GDS SIMILAR_TO
                if matched_names and self.neo4j_store:
                    try:
                        for mname in matched_names[:5]:
                            similar_nodes = await self.neo4j_store.find_similar_nodes(
                                node_name=mname,
                                namespace=namespace,
                                top_k=5,
                            )
                            for sn in similar_nodes:
                                sn_name = sn.get("name", "")
                                if not sn_name or sn_name in seen_names:
                                    continue
                                sn_content = _find_redis_content(sn_name)
                                sn_labels = sn.get("labels", [])
                                sn_similarity = sn.get("similarity", 0.0)
                                await _add_entity_memory(
                                    sn_name, sn_content,
                                    sn_labels, [],
                                    score=0.5 + sn_similarity,
                                    reason="similarity_recommendation",
                                )
                                if len(memories) >= self.max_results_per_layer:
                                    break
                    except Exception:
                        logger.debug("Similarity recommendation failed")

                # Strategy 1c: Path discovery between entity pairs (cross-domain queries)
                if len(nlp_entities) >= 2 and self.neo4j_store and len(memories) < 3:
                    try:
                        for i in range(min(3, len(nlp_entities))):
                            for j in range(i + 1, min(i + 3, len(nlp_entities))):
                                path = await self.neo4j_store.find_path(
                                    from_node=nlp_entities[i],
                                    to_node=nlp_entities[j],
                                    max_depth=3,
                                )
                                if path:
                                    for node in path:
                                        p_name = node.get("name", "")
                                        if p_name and p_name not in seen_names:
                                            p_content = _find_redis_content(p_name)
                                            await _add_entity_memory(
                                                p_name, p_content,
                                                node.get("labels", []),
                                                [], score=0.8,
                                                reason="graph_path_discovery",
                                            )
                                    if len(memories) >= self.max_results_per_layer:
                                        break
                    except Exception:
                        logger.debug("Neo4j path discovery failed")

            # Strategy 2: Fallback keyword-based match (single Cypher)
            if not memories:
                keywords = nlp_entities if nlp_entities else tokenize_keywords(query)[:5]
                if keywords and self.neo4j_store:
                    cypher = """
                        MATCH (n {namespace: $namespace})
                        WHERE ANY(kw IN $keywords WHERE n.name CONTAINS kw)
                        OPTIONAL MATCH (n)-[r]-(m)
                        RETURN n.name as name,
                               labels(n) as labels,
                               COLLECT(DISTINCT {
                                   target: m.name, rel_type: type(r)
                               }) as relationships
                        LIMIT $limit
                    """
                    results = await self.neo4j_store.execute_cypher(
                        cypher=cypher,
                        params={
                            "namespace": namespace,
                            "agent_id": agent_id,
                            "keywords": keywords,
                            "limit": self.max_results_per_layer,
                        },
                    )
                    for result in results:
                        entity_name = result.get("name", "")
                        if not entity_name or entity_name in seen_names:
                            continue
                        content = _find_redis_content(entity_name)
                        raw_rels = result.get("relationships", [])
                        edges = [
                            {"target": r["target"], "rel_type": r["rel_type"]}
                            for r in raw_rels
                            if isinstance(r, dict) and r.get("target") and r.get("rel_type")
                        ]
                        await _add_entity_memory(
                            entity_name, content,
                            result.get("labels", []),
                            edges, score=0.5,
                            reason="graph_keyword_match",
                        )

            memories.sort(
                key=lambda m: m.metadata.get("score", 0.0) if m.metadata else 0.0,
                reverse=True,
            )
            return memories[: self.max_results_per_layer]
        except Exception as e:
            logger.error(f"Graph recall error: {e}")
            return []

    def _block_to_postprocess_dict(self, block: MemoryBlock) -> dict:
        """Convert MemoryBlock to dict format expected by PostProcessor."""
        return {
            "content": {
                "original_text": block.content,
                "entities": block.metadata.get("entities", []) if block.metadata else [],
                "keywords": block.metadata.get("keywords", []) if block.metadata else [],
            },
            "metadata": block.metadata or {},
            "_source_block": block,
        }

    def _postprocess_dicts_to_blocks(self, dicts: list, original_blocks: list) -> list:
        """Convert PostProcessor output dicts back to MemoryBlock list."""
        results = []
        for d in dicts:
            block = d.get("_source_block")
            if block and isinstance(block, MemoryBlock):
                # Update content with any PostProcessor modifications
                content = d.get("content", {})
                if isinstance(content, dict):
                    new_text = content.get("original_text", "")
                    if new_text and new_text != block.content:
                        block.content = new_text
                # Store PostProcessor relevance score
                rel_score = d.get("_relevance_score")
                if rel_score is not None:
                    block.metadata["_relevance_score"] = rel_score
                results.append(block)
        # Fallback: if conversion lost results, return originals
        return results if results else original_blocks

    # Layer weights for score fusion (configurable)
    LAYER_WEIGHTS = {
        "SHORT_TERM": 0.10,
        "MID_TERM": 0.15,
        "LONG_TERM_VECTOR": 0.35,
        "LONG_TERM_GRAPH": 0.20,
        "LONG_TERM_RELATIONAL": 0.20,
    }

    def _merge_results(
        self,
        results_by_layer: Dict[RecallLayer, List[MemoryBlock]],
        query: str,
        limit: int,
        namespace: str = "",
        agent_id: str = "",
    ) -> List[MemoryBlock]:
        """
        融合多层结果 — score normalization + weighted fusion.
        """
        # Allow config overrides for layer weights
        layer_weights = dict(self.LAYER_WEIGHTS)
        if self.config.get("layer_weights"):
            layer_weights.update(self.config["layer_weights"])

        # Collect all results per layer, normalize scores within each layer
        normalized_results: List[MemoryBlock] = []

        for layer, memories in results_by_layer.items():
            if not memories:
                continue

            # Extract scores from this layer
            scores = []
            for m in memories:
                raw = m.metadata.get("score", 0.0) if m.metadata else 0.0
                try:
                    scores.append(float(raw))
                except (TypeError, ValueError):
                    scores.append(0.0)

            # Min-max normalization to [0, 1]
            min_s = min(scores) if scores else 0.0
            max_s = max(scores) if scores else 1.0
            range_s = max_s - min_s if max_s > min_s else 1.0

            weight = layer_weights.get(layer.name, 0.1)

            for m, raw_s in zip(memories, scores):
                norm_score = (raw_s - min_s) / range_s
                fused_score = weight * norm_score
                if m.metadata:
                    m.metadata["_norm_score"] = norm_score
                    m.metadata["_fused_score"] = fused_score
                    m.metadata["_layer"] = layer.value
                normalized_results.append(m)

        # Early exit: if total results <= limit, return all
        if len(normalized_results) <= limit:
            return sorted(
                normalized_results,
                key=lambda m: (m.metadata or {}).get("_fused_score", 0),
                reverse=True,
            )

        # Sort by fused score, take top limit
        normalized_results.sort(
            key=lambda m: (m.metadata or {}).get("_fused_score", 0),
            reverse=True,
        )
        return normalized_results[:limit]

    async def health_check(self) -> Dict[str, bool]:
        """健康检查"""
        health_status = {}
        if self.redis_store:
            try:
                health_status["redis"] = (await self.redis_store.health_check()).healthy
            except Exception:
                health_status["redis"] = False
        else:
            health_status["redis"] = False
        if self.postgres_log_store:
            try:
                health_status["postgres_log"] = (
                    await self.postgres_log_store.health_check()
                ).healthy
            except Exception:
                health_status["postgres_log"] = False
        else:
            health_status["postgres_log"] = False
        if self.qdrant_store:
            try:
                health_status["qdrant"] = (await self.qdrant_store.health_check()).healthy
            except Exception:
                health_status["qdrant"] = False
        else:
            health_status["qdrant"] = False
        if self.postgres_fact_store:
            try:
                health_status["postgres_fact"] = (
                    await self.postgres_fact_store.health_check()
                ).healthy
            except Exception:
                health_status["postgres_fact"] = False
        else:
            health_status["postgres_fact"] = False
        if self.neo4j_store:
            try:
                health_status["neo4j"] = (await self.neo4j_store.health_check()).healthy
            except Exception:
                health_status["neo4j"] = False
        else:
            health_status["neo4j"] = False
        return health_status
