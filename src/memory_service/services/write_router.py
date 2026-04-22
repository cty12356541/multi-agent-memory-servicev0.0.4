"""Write router – routes memory writes to the correct storage tiers.

Handles:
- Single memory creation (write-through to all tiers)
- Bulk memory ingestion with NLP processing
- CRUD operation dispatch based on intent detection
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from ..core.constants import MemoryType

# Legacy imports used by create_memory / dispatch_crud — kept as lazy inside those methods.

logger = logging.getLogger(__name__)


async def _async_embed_and_upsert(
    mem_id: str,
    text: str,
    metadata: dict,
    qdrant_store,
    embedding_adapter=None,
    raise_on_failure: bool = False,
) -> None:
    """Background task: generate embedding and upsert to Qdrant. Best-effort by default."""
    if not text or not text.strip():
        logger.warning("Skipping embedding for %s: empty text", mem_id)
        return
    try:
        # Use shared adapter if provided, otherwise create one (backward compat)
        if embedding_adapter is None:
            import json
            import os
            from memory_service.adapters.ollama_embedding_adapter import OllamaEmbeddingAdapter

            config_candidates = [
                os.path.join(os.path.dirname(__file__), "..", "..", "..", "configs", "embedding.json"),
                os.path.join(os.path.dirname(__file__), "..", "..", "configs", "embedding.json"),
                os.path.join(os.getcwd(), "configs", "embedding.json"),
            ]
            config: dict = {}
            for candidate in config_candidates:
                candidate = os.path.normpath(candidate)
                if os.path.exists(candidate):
                    with open(candidate, "r", encoding="utf-8") as f:
                        config = json.load(f)
                    break

            embedding_cfg = config.get("embedding", {})
            ollama_cfg = embedding_cfg.get("available_providers", {}).get("ollama", {})
            embedding_adapter = OllamaEmbeddingAdapter({
                "base_url": ollama_cfg.get("base_url", "http://localhost:11434"),
                "model": embedding_cfg.get("model", "bge-m3"),
            })

        vector = await embedding_adapter.embed_text(text)
        if vector and qdrant_store:
            qdrant_meta = {**metadata, "mem_id": mem_id, "text": text, "content": text}
            await qdrant_store.insert(mem_id, vector, qdrant_meta)
            logger.info("Embedded and upserted %s to Qdrant", mem_id)
    except Exception:
        logger.exception("Failed to embed/upsert %s", mem_id)
        if raise_on_failure:
            raise


class WriteRouter:
    """Routes memory write operations to appropriate stores."""

    def __init__(self, **kwargs):
        if "stores" in kwargs:
            stores = kwargs["stores"]
            self.redis_store = stores.get("redis_store")
            self.log_store = stores.get("mid_term_log_store")
            self.fact_store = stores.get("postgres_fact_store")
            self.qdrant_store = stores.get("qdrant_store")
            self.neo4j_store = stores.get("neo4j_store")
        else:
            self.log_store = kwargs.get("log_store")
            self.fact_store = kwargs.get("fact_store")
            self.vector_store = kwargs.get("vector_store")
            self.redis_store = None
            self.qdrant_store = None
            self.neo4j_store = None

    # ------------------------------------------------------------------
    # Single memory creation
    # ------------------------------------------------------------------

    async def create_memory(
        self,
        key: str,
        value: Any,
        *,
        namespace: Dict[str, str],
        memory_type: str = "fact",
        tier: str = "mid",
        metadata: Optional[Dict[str, Any]] = None,
    ):
        """Create a single memory and persist it to the appropriate stores."""
        from ..domain.entities.memory import Memory

        now = datetime.now(timezone.utc)
        memory_id = str(uuid.uuid4())

        memory = Memory(
            id=memory_id,
            key=key,
            value=value,
            memory_type=memory_type,
            tier=tier,
            status="active",
            namespace=namespace,
            metadata=metadata or {},
            created_at=now,
            updated_at=now,
        )

        # Write to mid-term (log store)
        try:
            await self.log_store.store(memory)
            logger.debug("Stored memory %s in log store", memory_id)
        except Exception:
            logger.exception("Failed to store memory %s in log store", memory_id)

        # Write to long-term stores based on tier
        if tier in ("long", "mid"):
            try:
                await self.vector_store.upsert(memory)
                logger.debug("Upserted memory %s in vector store", memory_id)
            except Exception:
                logger.exception("Failed to upsert memory %s in vector store", memory_id)

        if tier == "long" and memory_type == "fact":
            try:
                await self.fact_store.store(memory)
                logger.debug("Stored memory %s in fact store", memory_id)
            except Exception:
                logger.exception("Failed to store memory %s in fact store", memory_id)

        return memory

    # ------------------------------------------------------------------
    # 5-tier parallel best-effort write
    # ------------------------------------------------------------------

    async def route_write(self, content: str, memcube, metadata: dict) -> dict:
        """Route MemCube to storage tiers based on content analysis. Best-effort: failures don't block."""
        _rw_t0 = time.perf_counter()
        from memory_service.services.write_adapters import (
            memcube_to_log_event,
            memcube_to_facts,
            memcube_to_neo4j_data,
            memcube_to_qdrant_metadata,
            memcube_to_redis_data,
        )
        from memory_service.services.routing_engine import RoutingEngine, RoutingZone
        from memory_service.core.concurrency import gather_with_concurrency

        mem_id = memcube.mem_id
        target_stores: list[str] = []

        # --- Intelligent routing: use pre-computed importance from NLP ---
        importance_score = (
            memcube.nlp_metadata.get("importance_score", 0.5)
            if hasattr(memcube, "nlp_metadata") and memcube.nlp_metadata
            else 0.5
        )
        content_dict = {
            "original_text": content,
            "entities": list(memcube.content.entities or []),
            "entity_types": dict(memcube.content.entity_types or {}),
            "relations": list(memcube.content.relations or []),
            "temporal": memcube.content.temporal,
            "emotional": memcube.content.emotional,
            "keywords": list(memcube.content.keywords or []),
            "type": memcube.type,
        }
        engine = RoutingEngine()
        zones = engine.route(content_dict, importance_score)
        zone_values = {z.value for z in zones}
        _rw_route = time.perf_counter()
        logger.info(
            "Routing decision for %s: importance=%.3f zones=%s",
            mem_id, importance_score, [z.value for z in zones],
        )

        # Use pre-computed keywords from memcube (avoids redundant jieba extraction)
        memcube_keywords = list(memcube.content.keywords or [])

        _store_timings: dict[str, float] = {}  # store_name → ms

        async def _write_redis():
            _t0 = time.perf_counter()
            if not self.redis_store:
                return
            try:
                from memory_service.domain.entities import MemoryBlock
                from memory_service.core.constants import MemoryType

                redis_data = memcube_to_redis_data(memcube, metadata)
                block = MemoryBlock(
                    rank=0,
                    memory_type=MemoryType.SHORT_TERM,
                    title=redis_data.get("type", ""),
                    content=redis_data.get("content", ""),
                    reason="write_router",
                    source_refs=[f"mem:{mem_id}"],
                    confidence=1.0,
                    namespace=metadata.get("namespace", ""),
                    metadata=redis_data,
                )
                await self.redis_store.set(mem_id, block)
                if memcube_keywords:
                    await self.redis_store.build_inverted_index_for_memory(
                        metadata.get("namespace", ""), mem_id, memcube_keywords
                    )
                target_stores.append("redis_store")
            except Exception:
                logger.exception("Redis write failed for %s", mem_id)
            finally:
                _store_timings["redis"] = (time.perf_counter() - _t0) * 1000

        async def _write_pg_log():
            _t0 = time.perf_counter()
            if not self.log_store:
                return
            try:
                event = memcube_to_log_event(memcube, metadata)
                await self.log_store.append(event)
                target_stores.append("mid_term_log_store")
            except Exception:
                logger.exception("PG-Log write failed for %s", mem_id)
            finally:
                _store_timings["pg_log"] = (time.perf_counter() - _t0) * 1000

        async def _write_pg_facts():
            _t0 = time.perf_counter()
            if not self.fact_store:
                return
            try:
                facts = memcube_to_facts(memcube, metadata)
                if facts:
                    fact_dicts = [f.to_dict() for f in facts]
                    try:
                        await self.fact_store.batch_insert("facts", fact_dicts)
                    except AttributeError:
                        # Fallback for stores without batch_insert
                        for fd in fact_dicts:
                            await self.fact_store.insert("facts", fd)
                    target_stores.append("postgres_fact_store")
            except Exception:
                logger.exception("PG-Facts write failed for %s", mem_id)
            finally:
                _store_timings["pg_facts"] = (time.perf_counter() - _t0) * 1000

        async def _write_qdrant():
            _t0 = time.perf_counter()
            if not self.qdrant_store:
                return
            try:
                qdrant_meta = memcube_to_qdrant_metadata(memcube, metadata)
                await _async_embed_and_upsert(mem_id, content, qdrant_meta, self.qdrant_store, raise_on_failure=True)
                target_stores.append("qdrant_store")
            except Exception:
                logger.exception("Qdrant dispatch failed for %s", mem_id)
            finally:
                _store_timings["qdrant"] = (time.perf_counter() - _t0) * 1000

        async def _write_neo4j():
            _t0 = time.perf_counter()
            if not self.neo4j_store:
                return
            try:
                nodes, rels = memcube_to_neo4j_data(memcube, metadata)
                # Use batch operations if available (UNWIND-based)
                if hasattr(self.neo4j_store, "batch_create_nodes"):
                    batch_nodes = []
                    for node in nodes:
                        label = node.pop("type", "Entity")
                        batch_nodes.append({"label": label, "properties": node})
                    name_to_id = await self.neo4j_store.batch_create_nodes(batch_nodes)

                    if rels and name_to_id:
                        batch_rels = []
                        for rel in rels:
                            subj_name = rel.pop("subject", "")
                            pred = rel.pop("predicate", "RELATED_TO")
                            obj_name = rel.pop("object", "")
                            from_id = name_to_id.get(subj_name, subj_name)
                            to_id = name_to_id.get(obj_name, obj_name)
                            if from_id and to_id:
                                batch_rels.append({
                                    "from_node": from_id,
                                    "to_node": to_id,
                                    "rel_type": pred,
                                    "properties": rel,
                                })
                        if batch_rels:
                            await self.neo4j_store.batch_create_relationships(batch_rels)
                    if nodes or rels:
                        target_stores.append("neo4j_store")
                else:
                    # Fallback to sequential operations
                    name_to_node_id: dict[str, str] = {}
                    for node in nodes:
                        try:
                            label = node.pop("type", "Entity")
                            nid = await self.neo4j_store.create_node(label, node)
                            entity_name = node.get("name", "")
                            if entity_name and nid:
                                name_to_node_id[entity_name] = nid
                        except Exception:
                            logger.exception("Neo4j create_node failed in %s", mem_id)
                    rel_count = 0
                    for rel in rels:
                        try:
                            subj_name = rel.pop("subject")
                            pred = rel.pop("predicate")
                            obj_name = rel.pop("object")
                            from_id = name_to_node_id.get(subj_name, subj_name)
                            to_id = name_to_node_id.get(obj_name, obj_name)
                            await self.neo4j_store.create_relationship(from_id, to_id, pred, rel)
                            rel_count += 1
                        except Exception:
                            logger.exception("Neo4j create_relationship failed in %s", mem_id)
                    if nodes or rel_count > 0:
                        target_stores.append("neo4j_store")
            except Exception:
                logger.exception("Neo4j write failed for %s", mem_id)
            finally:
                _store_timings["neo4j"] = (time.perf_counter() - _t0) * 1000

        async def _write_neo4j_properties():
            """Write entity attribute data as property merges (no new edges)."""
            _t0 = time.perf_counter()
            if not self.neo4j_store:
                return
            try:
                nodes, _ = memcube_to_neo4j_data(memcube, metadata)
                ns = metadata.get("namespace", "")
                for node in nodes[:10]:
                    entity_name = node.get("name", "")
                    if not entity_name:
                        continue
                    node_type = node.pop("type", "Entity")
                    props = {k: v for k, v in node.items() if k != "name"}
                    props["_last_updated"] = datetime.now(timezone.utc).isoformat()
                    await self.neo4j_store.merge_entity_properties(
                        entity_name=entity_name,
                        namespace=ns,
                        properties=props,
                        label=node_type,
                    )
                if nodes:
                    target_stores.append("neo4j_store")
            except Exception:
                logger.exception("Neo4j property merge failed for %s", mem_id)
            finally:
                _store_timings["neo4j_prop"] = (time.perf_counter() - _t0) * 1000

        # Conditional writes based on routing zones
        write_tasks = []
        if "redis" in zone_values:
            write_tasks.append(_write_redis())
        if "pg_log" in zone_values:
            write_tasks.append(_write_pg_log())
        if "qdrant" in zone_values:
            write_tasks.append(_write_qdrant())
        if "neo4j_rel" in zone_values:
            write_tasks.append(_write_neo4j())
        if "neo4j_prop" in zone_values and "neo4j_rel" not in zone_values:
            write_tasks.append(_write_neo4j_properties())
        if "pg_facts" in zone_values:
            write_tasks.append(_write_pg_facts())
        if write_tasks:
            await asyncio.gather(*write_tasks, return_exceptions=True)

        _rw_end = time.perf_counter()
        _timings_str = " ".join(f"{k}={v:.0f}ms" for k, v in sorted(_store_timings.items(), key=lambda x: -x[1]))
        logger.info(
            "[PROFILE route_write] %s total=%.1fms route=%.1fms stores=%.1fms | %s",
            mem_id,
            (_rw_end - _rw_t0) * 1000,
            (_rw_route - _rw_t0) * 1000,
            (_rw_end - _rw_route) * 1000,
            _timings_str,
        )

        return {
            "success": True,
            "decision": {"target_stores": list(set(target_stores))},
            "mem_id": mem_id,
        }

    # ------------------------------------------------------------------
    # Bulk ingestion
    # ------------------------------------------------------------------

    async def bulk_ingest(
        self,
        items: List[Dict[str, Any]],
        *,
        namespace: Dict[str, str],
        options: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """Ingest a batch of memory items.

        Each item dict should contain:
          - content: str (text content)
          - item_type: str ("conversation" | "structured")
          - metadata: dict (optional)

        Returns a list of result dicts with success/failure info.

        Conversation items are batched through a single NLP pipeline for
        GPU efficiency.  Structured items pass through unchanged (no NLP).
        Error isolation is preserved: one bad item does not kill the batch.
        """
        opts = options or {}
        results: List[Dict[str, Any]] = []

        if not items:
            return results

        # ── Phase A: Separate conversation and structured items ──
        conversation_items: List[Tuple[int, Dict[str, Any], str]] = []
        structured_items: List[Tuple[int, Dict[str, Any], str]] = []

        for idx, item in enumerate(items):
            try:
                content = item["content"]
                item_type = item.get("item_type", "conversation")
                if item_type == "conversation":
                    conversation_items.append((idx, item, content))
                else:
                    structured_items.append((idx, item, content))
            except Exception:
                results.append(
                    {
                        "index": idx,
                        "success": False,
                        "message": "Invalid item: missing 'content' key",
                        "memories_created": 0,
                        "memory_ids": [],
                    }
                )

        # ── Phase B: Cross-document batch NLP for conversation items ──
        conv_nlp_results: List[dict] = []
        generator = None

        if conversation_items:
            from nlp.structured_memory_generator import StructuredMemoryGenerator
            from memory_service.core.config import get_config

            generator = StructuredMemoryGenerator()
            all_texts = [content for _, _, content in conversation_items]

            # Determine batch size from NLPConfig (default 64)
            batch_size = 64
            try:
                config = get_config()
                if config.nlp and config.nlp.batch_size:
                    batch_size = config.nlp.batch_size
            except Exception:
                pass

            # Chunk the item-texts list into GPU-friendly batches
            for i in range(0, len(all_texts), batch_size):
                batch = all_texts[i : i + batch_size]
                try:
                    batch_results = generator.hanlp.batch_extract_parallel(
                        batch, extract_relations=True
                    )
                    conv_nlp_results.extend(batch_results)
                except Exception:
                    # Batch-level failure → serial fallback for this chunk
                    logger.warning(
                        "Batch NLP failed at offset %d, falling back to serial", i
                    )
                    for text in batch:
                        try:
                            result = generator.hanlp._extract_single(text, True)
                            conv_nlp_results.append(result)
                        except Exception:
                            conv_nlp_results.append({})

        # ── Phase C: Distribute NLP results → MemCube → Memory ──
        if conversation_items:
            from nlp.memcube import create_memcube
            from ..domain.entities.memory import Memory

            memory_type = opts.get("memory_type", "fact")
            tier = opts.get("tier", "mid")

            for arr_idx, (orig_idx, item, content) in enumerate(conversation_items):
                try:
                    # Empty content → 0 memories (matches old generate("") behaviour)
                    if not content or not content.strip():
                        results.append(
                            {
                                "index": orig_idx,
                                "success": True,
                                "message": "Created 0 memories",
                                "memories_created": 0,
                                "memory_ids": [],
                            }
                        )
                        continue

                    item_metadata = item.get("metadata", {})
                    nlp = (
                        conv_nlp_results[arr_idx]
                        if arr_idx < len(conv_nlp_results)
                        else {}
                    )

                    # Handle BOTH result shapes:
                    #   batch inner-catch → {"entities": [], "relations": [], "keywords": []}
                    #   serial fallback   → {}
                    entities = nlp.get("entities", []) if isinstance(nlp, dict) else []
                    relations = nlp.get("relations", []) if isinstance(nlp, dict) else []
                    keywords = nlp.get("keywords", []) if isinstance(nlp, dict) else []

                    temporal = generator._extract_temporal(content)
                    sentiment = generator.analyze_sentiment(content)

                    memcube = create_memcube(
                        text=content,
                        mem_type="auto",
                        entities=entities,
                        relations=relations,
                        keywords=[k for k, _ in keywords] if keywords else [],
                        temporal=temporal,
                        emotional=sentiment,
                        sensitivity="auto",
                    )

                    memcube.nlp_metadata = {
                        "entities": [e[0] for e in entities] if entities else [],
                        "entity_types": (
                            {e[0]: e[1] for e in entities} if entities else {}
                        ),
                        "keywords": [k[0] for k in keywords] if keywords else [],
                        "intent": None,
                    }

                    mem_meta = {
                        **item_metadata,
                        "nlp_metadata": memcube.nlp_metadata,
                    }

                    # Route through WriteRouter for full 5-dimension write
                    route_result = await self.route_write(
                        content=memcube.content.original_text,
                        memcube=memcube,
                        metadata={
                            **namespace,
                            **mem_meta,
                            "memcube_type": memcube.type,
                            "entities": memcube.content.entities,
                            "keywords": memcube.content.keywords,
                            "sensitivity": memcube.sensitivity,
                        },
                    )

                    results.append(
                        {
                            "index": orig_idx,
                            "success": route_result.get("success", False),
                            "message": f"Routed to: {', '.join(route_result.get('decision', {}).get('target_stores', []))}",
                            "memories_created": 1,
                            "memory_ids": [memcube.mem_id],
                        }
                    )

                except Exception as exc:
                    logger.exception(
                        "Bulk ingest failed for conversation item %d", orig_idx
                    )
                    results.append(
                        {
                            "index": orig_idx,
                            "success": False,
                            "message": str(exc),
                            "memories_created": 0,
                            "memory_ids": [],
                        }
                    )

        # ── Structured items: no NLP, pass through unchanged ──
        for orig_idx, item, content in structured_items:
            try:
                item_metadata = item.get("metadata", {})
                memories = await self._process_structured_item(
                    content, namespace, opts, item_metadata
                )
                results.append(
                    {
                        "index": orig_idx,
                        "success": True,
                        "message": f"Created {len(memories)} memories",
                        "memories_created": len(memories),
                        "memory_ids": [m.id for m in memories],
                    }
                )
            except Exception as exc:
                logger.exception(
                    "Bulk ingest failed for structured item %d", orig_idx
                )
                results.append(
                    {
                        "index": orig_idx,
                        "success": False,
                        "message": str(exc),
                        "memories_created": 0,
                        "memory_ids": [],
                    }
                )

        # Maintain original item order
        results.sort(key=lambda r: r["index"])
        return results

    async def _process_conversation_item(
        self,
        content: str,
        namespace: Dict[str, str],
        options: Dict[str, Any],
        metadata: Dict[str, Any],
    ) -> List:  # List[Memory] — lazy import inside create_memory
        """Process a conversation text item through NLP pipeline."""
        from nlp.structured_memory_generator import StructuredMemoryGenerator
        from ..domain.entities.memory import Memory

        generator = StructuredMemoryGenerator()
        extracted = generator.generate(content)

        memories: List[Memory] = []
        memory_type = options.get("memory_type", "fact")
        tier = options.get("tier", "mid")

        for mem_data in extracted:
            key = mem_data.get("key", f"conv_{uuid.uuid4().hex[:8]}")
            value = mem_data.get("value", mem_data.get("text", ""))
            mem_meta = {**metadata, **mem_data.get("metadata", {})}

            memory = await self.create_memory(
                key=key,
                value=value,
                namespace=namespace,
                memory_type=memory_type,
                tier=tier,
                metadata=mem_meta,
            )
            memories.append(memory)

        return memories

    async def _process_structured_item(
        self,
        content: str,
        namespace: Dict[str, str],
        options: Dict[str, Any],
        metadata: Dict[str, Any],
    ) -> List:  # List[Memory] — lazy import inside create_memory
        """Process a structured JSON memory item."""
        import json
        from ..domain.entities.memory import Memory

        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            data = [{"key": f"struct_{uuid.uuid4().hex[:8]}", "value": content}]

        if not isinstance(data, list):
            data = [data]

        memories: List[Memory] = []
        memory_type = options.get("memory_type", "fact")
        tier = options.get("tier", "mid")

        for entry in data:
            key = entry.get("key", f"struct_{uuid.uuid4().hex[:8]}")
            value = entry.get("value", entry)
            mem_meta = {**metadata, **entry.get("metadata", {})}

            memory = await self.create_memory(
                key=key,
                value=value,
                namespace=namespace,
                memory_type=memory_type,
                tier=tier,
                metadata=mem_meta,
            )
            memories.append(memory)

        return memories

    # ------------------------------------------------------------------
    # CRUD dispatch
    # ------------------------------------------------------------------

    async def dispatch_crud(
        self,
        operation: str,
        *,
        content: str,
        namespace: Dict[str, str],
        context: Optional[Dict[str, Any]] = None,
        top_k: int = 5,
    ) -> Dict[str, Any]:
        """Dispatch a CRUD operation based on the detected intent.

        Args:
            operation: One of "create", "read", "update", "delete"
            content: The user input text
            namespace: Namespace for the operation
            context: Additional context
            top_k: Number of results for read operations

        Returns:
            Dict with operation result
        """
        if operation == "create":
            return await self._handle_create(content, namespace, context or {})
        elif operation == "read":
            return await self._handle_read(content, namespace, top_k)
        elif operation == "update":
            return await self._handle_update(content, namespace, context or {})
        elif operation == "delete":
            return await self._handle_delete(content, namespace)
        else:
            return {"success": False, "message": f"Unknown operation: {operation}"}

    async def _handle_create(
        self,
        content: str,
        namespace: Dict[str, str],
        context: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Handle a create operation."""
        key = context.get("key", f"smart_{uuid.uuid4().hex[:8]}")
        memory_type = context.get("memory_type", "fact")
        tier = context.get("tier", "mid")

        memory = await self.create_memory(
            key=key,
            value=content,
            namespace=namespace,
            memory_type=memory_type,
            tier=tier,
            metadata=context,
        )
        return {
            "success": True,
            "message": "Memory created",
            "item": memory.to_dict()
            if hasattr(memory, "to_dict")
            else {"id": memory.id, "key": memory.key},
        }

    async def _handle_read(
        self,
        query: str,
        namespace: Dict[str, str],
        top_k: int = 5,
    ) -> Dict[str, Any]:
        """Handle a read/recall operation."""
        try:
            results = await self.vector_store.search(
                query=query,
                namespace=namespace,
                top_k=top_k,
            )
            items = []
            for mem in results:
                item = (
                    mem.to_dict()
                    if hasattr(mem, "to_dict")
                    else {"id": mem.id, "key": mem.key, "value": mem.value}
                )
                if hasattr(mem, "score") and mem.score is not None:
                    item["score"] = mem.score
                items.append(item)

            return {
                "success": True,
                "message": f"Found {len(items)} memories",
                "items": items,
                "total": len(items),
            }
        except Exception as exc:
            logger.exception("Read operation failed")
            return {"success": False, "message": str(exc), "items": [], "total": 0}

    async def _handle_update(
        self,
        content: str,
        namespace: Dict[str, str],
        context: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Handle an update operation across all 5 storage dimensions."""
        memory_id = context.get("id")
        if not memory_id:
            return {"success": False, "message": "Update requires a memory ID in context"}

        try:
            memory = await self.fact_store.get(memory_id)
            if memory is None:
                return {"success": False, "message": f"Memory {memory_id} not found"}

            memory.value = content
            memory.updated_at = datetime.now(timezone.utc)
            if "metadata" in context:
                memory.metadata.update(context["metadata"])

            # Parallel updates across all dimensions
            async def _update_pg():
                try:
                    await self.fact_store.update(memory)
                except Exception:
                    logger.exception("PG update failed for %s", memory_id)

            async def _update_vector():
                try:
                    await self.vector_store.upsert(memory)
                except Exception:
                    logger.exception("Vector upsert failed for %s", memory_id)

            async def _update_neo4j():
                if not self.neo4j_store:
                    return
                try:
                    entities = memory.metadata.get("entities", []) if memory.metadata else []
                    ns = namespace.get("namespace", "default") if isinstance(namespace, dict) else str(namespace)
                    for entity in entities[:5]:
                        await self.neo4j_store.merge_entity_properties(
                            entity_name=entity,
                            namespace=ns,
                            properties={"_last_updated": datetime.now(timezone.utc).isoformat()},
                        )
                except Exception:
                    logger.exception("Neo4j update failed for %s", memory_id)

            async def _update_redis():
                if not self.redis_store:
                    return
                try:
                    from memory_service.domain.entities import MemoryBlock
                    from memory_service.core.constants import MemoryType

                    block = MemoryBlock(
                        rank=0,
                        memory_type=MemoryType.SHORT_TERM,
                        title="update",
                        content=content,
                        reason="update",
                        namespace=namespace.get("namespace", "default") if isinstance(namespace, dict) else str(namespace),
                        metadata=memory.metadata or {},
                    )
                    await self.redis_store.set(memory_id, block)
                except Exception:
                    logger.exception("Redis update failed for %s", memory_id)

            await asyncio.gather(
                _update_pg(), _update_vector(), _update_neo4j(), _update_redis(),
                return_exceptions=True,
            )

            return {
                "success": True,
                "message": "Memory updated across all dimensions",
                "item": memory.to_dict() if hasattr(memory, "to_dict") else {"id": memory.id, "key": memory.key},
            }
        except Exception as exc:
            logger.exception("Update operation failed for %s", memory_id)
            return {"success": False, "message": str(exc)}

    async def _handle_delete(
        self,
        content: str,
        namespace: Dict[str, str],
    ) -> Dict[str, Any]:
        """Handle a soft-delete operation across all 5 storage dimensions."""
        memory_id = content.strip()
        if not memory_id:
            return {"success": False, "message": "Delete requires a memory ID"}

        try:
            memory = await self.fact_store.get(memory_id)
            if memory is None:
                return {"success": False, "message": f"Memory {memory_id} not found"}

            ns = namespace.get("namespace", "default") if isinstance(namespace, dict) else str(namespace)

            async def _soft_delete_pg():
                memory.status = "archived"
                memory.updated_at = datetime.now(timezone.utc)
                await self.fact_store.update(memory)

            async def _delete_neo4j():
                if not self.neo4j_store:
                    return
                try:
                    await self.neo4j_store.delete_relationships_by_source(memory_id, ns)
                except Exception:
                    logger.exception("Neo4j delete failed for %s", memory_id)

            async def _delete_redis():
                if not self.redis_store:
                    return
                try:
                    await self.redis_store.delete(memory_id)
                except Exception:
                    logger.exception("Redis delete failed for %s", memory_id)

            async def _delete_qdrant():
                if not self.qdrant_store:
                    return
                try:
                    await self.qdrant_store.delete(memory_id)
                except Exception:
                    logger.exception("Qdrant delete failed for %s", memory_id)

            await asyncio.gather(
                _soft_delete_pg(), _delete_neo4j(), _delete_redis(), _delete_qdrant(),
                return_exceptions=True,
            )

            return {
                "success": True,
                "message": f"Memory {memory_id} deleted across all dimensions",
                "item": memory.to_dict() if hasattr(memory, "to_dict") else {"id": memory.id},
            }
        except Exception as exc:
            logger.exception("Delete operation failed for %s", memory_id)
            return {"success": False, "message": str(exc)}
