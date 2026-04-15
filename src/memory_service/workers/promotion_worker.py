"""Promotion worker - promotes eligible memories to long-term stores"""
from __future__ import annotations

import asyncio
import logging
import uuid
from typing import List

from memory_service.workers.base import BaseWorker
from memory_service.core.constants import PromotionStatus
from memory_service.domain.entities import MidTermLogEvent, create_memory_block
from memory_service.stores import QdrantVectorStore, PostgresFactStore, PostgresMidTermLogStore

logger = logging.getLogger(__name__)


class PromotionWorker(BaseWorker):
    """Background worker that promotes eligible mid-term memories to long-term storage."""

    def __init__(self, stores: dict, llm_adapter, embedding_adapter, config: dict):
        super().__init__(name="PromotionWorker", interval_seconds=config.get("promotion_interval_seconds", 300))
        # stores expected: mid_term_log_store, qdrant_store, postgres_fact_store
        self.mid_term_log_store: PostgresMidTermLogStore = stores["mid_term_log_store"]
        self.qdrant_store: QdrantVectorStore = stores["qdrant_store"]
        self.postgres_fact_store: PostgresFactStore = stores["postgres_fact_store"]
        self.llm_adapter = llm_adapter
        self.embedding_adapter = embedding_adapter
        self.config = config

    async def run_once(self) -> None:
        try:
            # 1. Query for memories not promoted and with sufficient importance
            filters = {
                "promotion_status": PromotionStatus.NOT_PROMOTED.value,
                # order_by can be used by the store; try to fetch latest first
                "order_by": "created_at DESC",
            }
            limit = int(self.config.get("promotion_batch_size", 20))
            memories: List[MidTermLogEvent] = await self.mid_term_log_store.query(filters, limit=limit, offset=0)

            eligible: List[MidTermLogEvent] = []
            for m in memories:
                imp = getattr(m, "importance_score", 0.0)
                if imp is not None and imp >= 0.65:
                    eligible.append(m)

            if not eligible:
                return

            for mem in eligible:
                # 2. Generate embedding and write to vector store
                vector = None
                try:
                    vector = await self.embedding_adapter.embed_text(mem.content)
                    await self.qdrant_store.insert(vector_id=mem.event_id, vector=vector, metadata={
                        "memory_id": mem.event_id,
                        "namespace": getattr(mem, "namespace", ""),
                        "agent_id": getattr(mem, "agent_id", ""),
                    })
                except Exception as e:
                    logger.error(f"Promotion: failed vector write for {mem.event_id}: {e}")
                    continue

                # 3. If highly important, extract simple facts and persist
                imp = getattr(mem, "importance_score", 0.0)
                if imp is not None and imp >= 0.8:
                    try:
                        # Try simple heuristic extraction: split by lines and semicolon-delimited facts
                        text = mem.content or ""
                        facts_extracted = []
                        for line in text.splitlines():
                            line = line.strip()
                            if not line:
                                continue
                            # heuristic: subject;preditcate;object
                            parts = [p.strip() for p in line.split(";")]
                            if len(parts) >= 3:
                                facts_extracted.append((parts[0], parts[1], parts[2]))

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
                                "created_at": mem.timestamp if hasattr(mem, "timestamp") else None,
                                "expires_at": None,
                            }
                            await self.postgres_fact_store.insert("facts", fact)
                    except Exception as e:
                        logger.exception(f"Promotion: facts extraction failed for {mem.event_id}: {e}")

                # 4. Update promotion_status to promoted
                try:
                    await self.mid_term_log_store.update_promotion_status(mem.event_id, PromotionStatus.PROMOTED.value)
                except Exception:
                    logger.exception("Promotion: failed to update promotion status")
                    # Continue with next memory
                # 5. Log a promotion event (soft log)
                logger.info(f"Promoted memory {mem.event_id} to long-term storage")

        except Exception:
            logger.exception("PromotionWorker encountered an unexpected error")
