import asyncio
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from memory_service.stores.mid_term.postgres_log_store import (
    MidTermLogEvent,
    PostgresMidTermLogStore,
)
from memory_service.stores.long_term_vector.qdrant_store import QdrantVectorStore
from memory_service.stores.long_term_relational.postgres_fact_store import PostgresFactStore
from memory_service.stores.long_term_graph.neo4j_store import Neo4jGraphStore
from memory_service.adapters.base import BaseEmbeddingAdapter
try:
    from memory_service.nlp.memcube import MemCubeSchema, classify_mem_type
except ImportError:
    from nlp.memcube import MemCubeSchema, classify_mem_type


logger = logging.getLogger(__name__)


@dataclass
class WriteRouteDecision:
    target_stores: List[str] = field(default_factory=list)
    mem_type: str = "knowledge"
    has_facts: bool = False
    has_relations: bool = False
    needs_embedding: bool = False
    reasoning: str = ""


class WriteRouter:
    def __init__(self, stores: dict, embedding_adapter: Optional[BaseEmbeddingAdapter] = None):
        self.mid_term_log_store: Optional[PostgresMidTermLogStore] = stores.get("mid_term_log_store")
        self.qdrant_store: Optional[QdrantVectorStore] = stores.get("qdrant_store")
        self.postgres_fact_store: Optional[PostgresFactStore] = stores.get("postgres_fact_store")
        self.neo4j_store: Optional[Neo4jGraphStore] = stores.get("neo4j_store")
        self.redis_store = stores.get("redis_store")
        self.embedding_adapter = embedding_adapter

    def analyze_and_route(
        self,
        content: str,
        memcube: Optional[MemCubeSchema] = None,
        metadata: Optional[dict] = None,
    ) -> WriteRouteDecision:
        metadata = metadata or {}

        target_stores = ["mid_term_log_store"]
        reasoning_parts = []
        has_facts = False
        has_relations = False
        needs_embedding = False

        if memcube is not None:
            mem_type = memcube.type or "knowledge"
            entities = memcube.content.entities if memcube.content else []
            relations = memcube.content.relations if memcube.content else []
        else:
            mem_type = classify_mem_type(content)
            entities = []
            relations = []

        if memcube is not None and memcube.content:
            entities = memcube.content.entities or []
            relations = memcube.content.relations or []

        if relations:
            has_relations = True
            has_facts = True
            if self.neo4j_store is not None:
                target_stores.append("neo4j_store")
                reasoning_parts.append(f"relations_detected({len(relations)})→Neo4j")
            if self.postgres_fact_store is not None:
                target_stores.append("postgres_fact_store")
                reasoning_parts.append(f"relations_detected({len(relations)})→PG-Fact")

        if mem_type in ("parameter", "knowledge"):
            if self.postgres_fact_store is not None and "postgres_fact_store" not in target_stores:
                target_stores.append("postgres_fact_store")
                reasoning_parts.append(f"mem_type={mem_type}→PG-Fact")
            has_facts = True

        if mem_type in ("event", "preference"):
            if self.embedding_adapter is not None and self.qdrant_store is not None:
                target_stores.append("qdrant_store")
                needs_embedding = True
                reasoning_parts.append(f"mem_type={mem_type}→Qdrant(embedding)")

        if entities and mem_type in ("parameter", "knowledge"):
            if self.neo4j_store is not None and "neo4j_store" not in target_stores:
                target_stores.append("neo4j_store")
                reasoning_parts.append(f"entities_detected({len(entities)})+mem_type={mem_type}→Neo4j")

        if not reasoning_parts:
            reasoning_parts.append("default_log_only→PG-Mid")

        decision = WriteRouteDecision(
            target_stores=target_stores,
            mem_type=mem_type,
            has_facts=has_facts,
            has_relations=has_relations,
            needs_embedding=needs_embedding,
            reasoning="; ".join(reasoning_parts),
        )

        logger.info(
            "WriteRouter decision: mem_type=%s, targets=%s, has_facts=%s, has_relations=%s, "
            "needs_embedding=%s, reasoning=%s",
            decision.mem_type,
            decision.target_stores,
            decision.has_facts,
            decision.has_relations,
            decision.needs_embedding,
            decision.reasoning,
        )

        return decision

    async def route_write(
        self,
        content: str,
        memcube: Optional[MemCubeSchema] = None,
        metadata: Optional[dict] = None,
    ) -> dict:
        metadata = metadata or {}
        decision = self.analyze_and_route(content, memcube=memcube, metadata=metadata)

        results: Dict[str, Any] = {
            "decision": {
                "target_stores": decision.target_stores,
                "mem_type": decision.mem_type,
                "has_facts": decision.has_facts,
                "has_relations": decision.has_relations,
                "needs_embedding": decision.needs_embedding,
                "reasoning": decision.reasoning,
            },
            "writes": {},
            "errors": [],
        }

        namespace = metadata.get("namespace", "default")
        agent_id = metadata.get("agent_id", "user")
        mem_id = memcube.mem_id if memcube else f"wr_{datetime.now(timezone.utc).strftime('%Y%m%d')}_{uuid.uuid4().hex[:8]}"

        if "mid_term_log_store" in decision.target_stores:
            try:
                log_result = await self._write_mid_term_log(content, mem_id, namespace, agent_id, metadata)
                results["writes"]["mid_term_log_store"] = log_result
                logger.info("Wrote to PG-Mid: mem_id=%s", mem_id)
            except Exception as e:
                error_msg = f"mid_term_log_store write failed: {e}"
                results["errors"].append(error_msg)
                logger.error(error_msg)

        if "postgres_fact_store" in decision.target_stores and decision.has_facts:
            try:
                fact_results = await self._write_facts(content, memcube, mem_id, namespace, agent_id, metadata)
                results["writes"]["postgres_fact_store"] = fact_results
                logger.info("Wrote to PG-Fact: mem_id=%s, facts_count=%d", mem_id, len(fact_results))
            except Exception as e:
                error_msg = f"postgres_fact_store write failed: {e}"
                results["errors"].append(error_msg)
                logger.error(error_msg)

        if "qdrant_store" in decision.target_stores and decision.needs_embedding:
            try:
                vector_result = await self._write_vector(content, mem_id, namespace, agent_id, metadata)
                results["writes"]["qdrant_store"] = vector_result
                logger.info("Wrote to Qdrant: mem_id=%s", mem_id)
            except Exception as e:
                error_msg = f"qdrant_store write failed: {e}"
                results["errors"].append(error_msg)
                logger.error(error_msg)

        if "neo4j_store" in decision.target_stores and decision.has_relations:
            try:
                graph_result = await self._write_graph(memcube, namespace, agent_id, metadata)
                results["writes"]["neo4j_store"] = graph_result
                logger.info("Wrote to Neo4j: mem_id=%s", mem_id)
            except Exception as e:
                error_msg = f"neo4j_store write failed: {e}"
                results["errors"].append(error_msg)
                logger.error(error_msg)

        results["success"] = len(results["errors"]) == 0
        logger.info(
            "route_write completed: mem_id=%s, success=%s, targets=%d, errors=%d",
            mem_id,
            results["success"],
            len(decision.target_stores),
            len(results["errors"]),
        )

        return results

    async def _write_mid_term_log(
        self,
        content: str,
        mem_id: str,
        namespace: str,
        agent_id: str,
        metadata: dict,
    ) -> dict:
        if self.mid_term_log_store is None:
            raise RuntimeError("mid_term_log_store not available")

        event = MidTermLogEvent(
            event_id=mem_id,
            task_id=metadata.get("task_id", namespace),
            agent_id=agent_id,
            event_type=metadata.get("event_type", "memory_write"),
            content=content,
            metadata=metadata,
        )

        success = await self.mid_term_log_store.append(event)
        return {"event_id": mem_id, "success": success}

    async def _write_facts(
        self,
        content: str,
        memcube: Optional[MemCubeSchema],
        mem_id: str,
        namespace: str,
        agent_id: str,
        metadata: dict,
    ) -> list:
        if self.postgres_fact_store is None:
            raise RuntimeError("postgres_fact_store not available")

        facts_data = []

        if memcube is not None and memcube.content and memcube.content.relations:
            for relation_str in memcube.content.relations:
                parts = relation_str.split("->")
                if len(parts) >= 3:
                    subject = parts[0].strip()
                    predicate = parts[1].strip()
                    obj = "->".join(p.strip() for p in parts[2:]).strip()
                else:
                    continue

                fact_id = f"fact_{uuid.uuid4().hex[:12]}"
                data = {
                    "fact_id": fact_id,
                    "subject": subject,
                    "predicate": predicate,
                    "object": obj,
                    "namespace": namespace,
                    "agent_id": agent_id,
                    "confidence": metadata.get("confidence", 0.8),
                }
                facts_data.append(data)

        if not facts_data and memcube is not None and memcube.content and memcube.content.entities:
            entities = memcube.content.entities
            for entity in entities:
                fact_id = f"fact_{uuid.uuid4().hex[:12]}"
                entity_type = memcube.content.entity_types.get(entity, "ENTITY")
                data = {
                    "fact_id": fact_id,
                    "subject": entity,
                    "predicate": "is_type",
                    "object": entity_type,
                    "namespace": namespace,
                    "agent_id": agent_id,
                    "confidence": metadata.get("confidence", 0.7),
                }
                facts_data.append(data)

        if not facts_data:
            fact_id = f"fact_{uuid.uuid4().hex[:12]}"
            data = {
                "fact_id": fact_id,
                "subject": namespace,
                "predicate": "has_content",
                "object": content[:500],
                "namespace": namespace,
                "agent_id": agent_id,
                "confidence": metadata.get("confidence", 0.6),
            }
            facts_data.append(data)

        inserted_ids = []
        for data in facts_data:
            try:
                record_id = await self.postgres_fact_store.insert("facts", data)
                inserted_ids.append(record_id)
            except Exception as e:
                logger.error("Failed to insert fact %s: %s", data.get("fact_id"), e)

        return [{"fact_id": fid, "inserted": True} for fid in inserted_ids]

    async def _write_vector(
        self,
        content: str,
        mem_id: str,
        namespace: str,
        agent_id: str,
        metadata: dict,
    ) -> dict:
        if self.qdrant_store is None:
            raise RuntimeError("qdrant_store not available")
        if self.embedding_adapter is None:
            raise RuntimeError("embedding_adapter not available")

        vector = await self.embedding_adapter.embed_text(content)

        vector_metadata = {
            "mem_id": mem_id,
            "namespace": namespace,
            "agent_id": agent_id,
            "content": content[:1000],
            "mem_type": metadata.get("mem_type", "knowledge"),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        if metadata:
            for key in ("keywords", "entities", "sensitivity"):
                if key in metadata:
                    vector_metadata[key] = metadata[key]

        success = await self.qdrant_store.insert(
            vector_id=mem_id,
            vector=vector,
            metadata=vector_metadata,
        )

        return {"vector_id": mem_id, "success": success, "dimension": len(vector)}

    async def _write_graph(
        self,
        memcube: Optional[MemCubeSchema],
        namespace: str,
        agent_id: str,
        metadata: dict,
    ) -> dict:
        if self.neo4j_store is None:
            raise RuntimeError("neo4j_store not available")

        if memcube is None or memcube.content is None:
            return {"nodes_created": 0, "relationships_created": 0}

        entities = memcube.content.entities or []
        relations = memcube.content.relations or []
        entity_types = memcube.content.entity_types or {}

        node_ids = {}
        for entity in entities:
            label = entity_types.get(entity, "Entity")
            try:
                node_id = await self.neo4j_store.create_node(
                    label=label,
                    properties={
                        "name": entity,
                        "namespace": namespace,
                        "agent_id": agent_id,
                        "mem_id": memcube.mem_id,
                    },
                )
                node_ids[entity] = node_id
                logger.debug("Created Neo4j node: entity=%s, label=%s, node_id=%s", entity, label, node_id)
            except Exception as e:
                logger.error("Failed to create node for entity %s: %s", entity, e)

        relationships_created = 0
        for relation_str in relations:
            parts = relation_str.split("->")
            if len(parts) < 3:
                continue

            subject = parts[0].strip()
            rel_type = parts[1].strip()
            obj = "->".join(p.strip() for p in parts[2:]).strip()

            if subject not in node_ids:
                try:
                    label = entity_types.get(subject, "Entity")
                    node_id = await self.neo4j_store.create_node(
                        label=label,
                        properties={"name": subject, "namespace": namespace, "agent_id": agent_id},
                    )
                    node_ids[subject] = node_id
                except Exception as e:
                    logger.error("Failed to create implicit node %s: %s", subject, e)
                    continue

            if obj not in node_ids:
                try:
                    label = entity_types.get(obj, "Entity")
                    node_id = await self.neo4j_store.create_node(
                        label=label,
                        properties={"name": obj, "namespace": namespace, "agent_id": agent_id},
                    )
                    node_ids[obj] = node_id
                except Exception as e:
                    logger.error("Failed to create implicit node %s: %s", obj, e)
                    continue

            try:
                success = await self.neo4j_store.create_relationship(
                    from_node=node_ids[subject],
                    to_node=node_ids[obj],
                    rel_type=rel_type,
                    properties={
                        "namespace": namespace,
                        "agent_id": agent_id,
                        "mem_id": memcube.mem_id,
                    },
                )
                if success:
                    relationships_created += 1
                    logger.debug("Created Neo4j relationship: %s -[%s]-> %s", subject, rel_type, obj)
            except Exception as e:
                logger.error("Failed to create relationship %s -[%s]-> %s: %s", subject, rel_type, obj, e)

        return {
            "nodes_created": len(node_ids),
            "relationships_created": relationships_created,
            "node_ids": node_ids,
        }
