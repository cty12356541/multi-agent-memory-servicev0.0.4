"""Promotion worker - promotes eligible memories to long-term stores (NLP-based, no LLM)"""
from __future__ import annotations

import logging
import uuid
from typing import List

from memory_service.workers.base import BaseWorker
from memory_service.core.constants import PromotionStatus
from memory_service.domain.entities import MidTermLogEvent
from memory_service.stores import QdrantVectorStore, PostgresFactStore, PostgresMidTermLogStore, Neo4jGraphStore
from memory_service.policies.policy_engine import PolicyEngine

logger = logging.getLogger(__name__)


class PromotionWorker(BaseWorker):
    """Background worker that promotes eligible mid-term memories to long-term storage."""

    def __init__(self, stores: dict, embedding_adapter=None, config: dict = None):
        super().__init__(name="PromotionWorker", interval_seconds=(config or {}).get("promotion_interval_seconds", 300))
        self.mid_term_log_store: PostgresMidTermLogStore = stores.get("mid_term_log_store")
        self.qdrant_store: QdrantVectorStore = stores.get("qdrant_store")
        self.postgres_fact_store: PostgresFactStore = stores.get("postgres_fact_store")
        self.neo4j_store: Neo4jGraphStore = stores.get("neo4j_store")
        self.embedding_adapter = embedding_adapter
        self.config = config or {}
        self.policy_engine = PolicyEngine(config=self.config)

    @staticmethod
    def _extract_facts_from_metadata(metadata: dict, text: str = "") -> list[tuple[str, str, str]]:
        """Extract (subject, predicate, object) triples from NLP relations in metadata.

        Primary: parse content.relations from NLP pipeline ("A->rel->B" format).
        Fallback: semicolon-split for backward compatibility.
        """
        facts: list[tuple[str, str, str]] = []

        # Primary: NLP-extracted relations from metadata
        relations = metadata.get("relations", [])
        if relations and isinstance(relations, list):
            for rel_str in relations:
                if "->" in str(rel_str):
                    parts = str(rel_str).split("->")
                    if len(parts) == 3 and all(p.strip() for p in parts):
                        facts.append((parts[0].strip(), parts[1].strip(), parts[2].strip()))

        # If NLP relations found, use them (with coreference resolution)
        if facts:
            entities = metadata.get("entities", [])
            entity_names = [e for e in entities if isinstance(e, str)]
            resolved = []
            for s, p, o in facts:
                # Resolve pronouns to most likely entity
                pronouns = {"他", "她", "它", "他们", "她们", "它们"}
                if s in pronouns and entity_names:
                    s = entity_names[0]  # Use first entity as antecedent
                if o in pronouns and len(entity_names) > 1:
                    o = entity_names[-1]  # Use last entity as antecedent
                resolved.append((s, p, o))
            return resolved

        # Fallback: semicolon-split (backward compatible)
        if text:
            for line in text.splitlines():
                line = line.strip()
                if not line:
                    continue
                parts = [p.strip() for p in line.split(";")]
                if len(parts) >= 3:
                    facts.append((parts[0], parts[1], parts[2]))

        return facts

    async def run_once(self) -> None:
        try:
            if not self.mid_term_log_store:
                logger.warning("PromotionWorker: mid_term_log_store not available, skipping")
                return

            filters = {
                "promotion_status": PromotionStatus.NOT_PROMOTED.value,
                "order_by": "created_at DESC",
            }
            limit = int(self.config.get("promotion_batch_size", 20))
            memories: List[MidTermLogEvent] = await self.mid_term_log_store.query(filters, limit=limit, offset=0)

            eligible: List[MidTermLogEvent] = []
            for m in memories:
                imp = getattr(m, "importance_score", 0.0)
                if imp is not None and imp >= self.policy_engine.promotion_policy.min_importance_for_promotion:
                    eligible.append(m)

            if not eligible:
                return

            for mem in eligible:
                vector = None
                if self.embedding_adapter and self.qdrant_store:
                    try:
                        vector = await self.embedding_adapter.embed_text(mem.content)
                        await self.qdrant_store.insert(
                            vector_id=mem.event_id,
                            vector=vector,
                            metadata={
                                "memory_id": mem.event_id,
                                "namespace": getattr(mem, "namespace", ""),
                                "agent_id": getattr(mem, "agent_id", ""),
                            },
                        )
                    except Exception as e:
                        logger.error(f"Promotion: failed vector write for {mem.event_id}: {e}")
                        continue

                imp = getattr(mem, "importance_score", 0.0)
                if imp is not None and imp >= self.policy_engine.promotion_policy.config.get("fact_promotion_threshold", 0.8) and self.postgres_fact_store:
                    try:
                        text = mem.content or ""
                        raw_meta = getattr(mem, "metadata", None)
                        meta_dict = raw_meta if isinstance(raw_meta, dict) else {}
                        facts_extracted = self._extract_facts_from_metadata(meta_dict, text)

                        for s, p, o in facts_extracted:
                            fact = {
                                "fact_id": f"fact_{uuid.uuid4().hex[:12]}",
                                "subject": s,
                                "predicate": p,
                                "object": o,
                                "namespace": getattr(mem, "namespace", ""),
                                "agent_id": getattr(mem, "agent_id", ""),
                                "confidence": 1.0,
                                "source": "promotion_extractor",
                                "metadata": {},
                                "created_at": getattr(mem, "timestamp", None),
                                "expires_at": None,
                            }
                            await self.postgres_fact_store.insert("facts", fact)
                    except Exception as e:
                        logger.exception(f"Promotion: facts extraction failed for {mem.event_id}: {e}")

                if self.neo4j_store:
                    try:
                        node_cache = {}
                        raw_meta = getattr(mem, "metadata", None)
                        if isinstance(raw_meta, dict):
                            meta_entities = raw_meta.get("entities", [])
                        else:
                            meta_entities = []
                        if not isinstance(meta_entities, list):
                            meta_entities = []
                        all_entity_names = list(meta_entities)
                        if imp is not None and imp >= self.policy_engine.promotion_policy.config.get("fact_promotion_threshold", 0.8):
                            raw_meta2 = getattr(mem, "metadata", None)
                            meta_dict2 = raw_meta2 if isinstance(raw_meta2, dict) else {}
                            neo4j_facts = self._extract_facts_from_metadata(meta_dict2, mem.content or "")
                            for s, p, o in neo4j_facts:
                                if s not in all_entity_names:
                                    all_entity_names.append(s)
                                if o not in all_entity_names:
                                    all_entity_names.append(o)
                        for entity_name in all_entity_names:
                            if entity_name not in node_cache:
                                nid = await self.neo4j_store.create_node(
                                    label="Entity",
                                    properties={"name": entity_name, "source": "promotion"},
                                )
                                node_cache[entity_name] = nid
                        if imp is not None and imp >= self.policy_engine.promotion_policy.config.get("fact_promotion_threshold", 0.8):
                            for s, p, o in neo4j_facts:
                                s_id = node_cache.get(s)
                                o_id = node_cache.get(o)
                                if s_id and o_id:
                                    await self.neo4j_store.create_relationship(
                                        from_node=s_id,
                                        to_node=o_id,
                                        rel_type=p.upper().replace(" ", "_"),
                                        properties={"source": "promotion"},
                                    )
                    except Exception as e:
                        logger.error(f"Promotion: Neo4j graph write failed for {mem.event_id}: {e}")

                try:
                    await self.mid_term_log_store.update_promotion_status(mem.event_id, PromotionStatus.PROMOTED.value)
                except Exception:
                    logger.exception("Promotion: failed to update promotion status")

                logger.info(f"Promoted memory {mem.event_id} to long-term storage")

        except Exception:
            logger.exception("PromotionWorker encountered an unexpected error")
