"""Log Summary background worker (NLP-based, no LLM)"""
from __future__ import annotations

import logging
from collections import defaultdict
from datetime import datetime
from typing import Dict, Any, List

from memory_service.workers.base import BaseWorker
from memory_service.domain.entities import MidTermLogEvent
from memory_service.stores import PostgresMidTermLogStore

logger = logging.getLogger(__name__)


class LogSummaryWorker(BaseWorker):
    """Aggregate recent logs per session/agent and create summaries using NLP heuristics."""

    def __init__(self, postgres_log_store: PostgresMidTermLogStore = None,
                 qdrant_store=None, embedding_adapter=None,
                 config: Dict[str, Any] = None):
        interval = (config or {}).get("log_summary_interval_seconds", (config or {}).get("log_summary_scan_interval_seconds", 600))
        super().__init__(name="LogSummaryWorker", interval_seconds=interval)
        self.postgres_log_store = postgres_log_store
        self.qdrant_store = qdrant_store
        self.embedding_adapter = embedding_adapter
        self.config = config or {}
        self.min_events = int(self.config.get("log_summary_min_events", 5))

    async def run_once(self) -> None:
        try:
            if not self.postgres_log_store:
                logger.warning("LogSummaryWorker: postgres_log_store not available, skipping")
                return

            limit = int(self.config.get("log_summary_list_recent_limit", 1000))
            logs: List[MidTermLogEvent] = await self.postgres_log_store.query(
                filters={"order_by": "timestamp DESC"},
                limit=limit,
                offset=0,
            )

            groups = defaultdict(list)
            for log in logs:
                key = (getattr(log, "task_id", ""), getattr(log, "agent_id", ""))
                groups[key].append(log)

            for (task_id, agent_id), items in groups.items():
                if len(items) < self.min_events:
                    continue

                contents = "\n".join([getattr(it, "content", "") for it in items if getattr(it, "content", None)])

                if not contents:
                    continue

                summary = self._generate_summary_nlp(contents)

                from memory_service.domain.entities import create_memory_block
                from memory_service.core.constants import MemoryType

                summary_event = create_memory_block(
                    MemoryType.MID_TERM_LOG,
                    summary,
                    title=f"log_summary_{task_id}_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
                    event_type="log_summary",
                    metadata={"sampled_group": (task_id, agent_id)},
                )
                await self.postgres_log_store.append(summary_event)

                # Also vectorize and store in Qdrant (parallel, non-blocking)
                if self.qdrant_store and self.embedding_adapter and summary:
                    try:
                        vector = await self.embedding_adapter.embed_text(summary)
                        if vector:
                            await self.qdrant_store.insert(
                                vector_id=f"summary_{summary_event.event_id}",
                                vector=vector,
                                metadata={
                                    "mem_id": summary_event.event_id,
                                    "type": "log_summary",
                                    "original_text": summary,
                                    "namespace": task_id,
                                    "agent_id": agent_id,
                                    "source": "log_summary_worker",
                                },
                            )
                    except Exception:
                        logger.debug("Qdrant write for log summary failed")

        except Exception:
            logger.exception("LogSummaryWorker encountered an error during run_once")

    def _generate_summary_nlp(self, contents: str) -> str:
        """Generate a summary using HanLP NLP + HierarchicalSummarizer.

        Falls back to simple keyword extraction if NLP components are unavailable.
        """
        lines = [l.strip() for l in contents.splitlines() if l.strip()]
        if not lines:
            return "Empty log"

        total_chars = sum(len(l) for l in lines)
        if total_chars < 100:
            return contents

        # Try HanLP + HierarchicalSummarizer
        try:
            from nlp.hanlp_engine import get_hanlp_engine
            from memory_service.services.hierarchical_summarizer import HierarchicalSummarizer

            hanlp = get_hanlp_engine()
            summarizer = HierarchicalSummarizer()

            # Extract entities from each line using HanLP
            all_entities = set()
            for line in lines:
                try:
                    result = hanlp._extract_single(line, extract_relations=False)
                    for entity, etype, conf in result.get("entities", []):
                        all_entities.add(entity)
                except Exception:
                    continue

            # Generate hierarchical summary
            summary_result = summarizer.generate_hierarchical_summary(contents, lines[:10])
            doc_summary = summary_result.doc_summary

            # Enrich summary with top entities
            if all_entities:
                top_entities = ", ".join(list(all_entities)[:8])
                return f"{doc_summary} [实体: {top_entities}]"
            return doc_summary

        except Exception:
            logger.debug("HanLP/HierarchicalSummarizer unavailable, using fallback summary")

        # Fallback: simple keyword frequency extraction (works for Chinese)
        from collections import Counter
        word_freq = Counter()
        for line in lines:
            # Simple Chinese word segmentation: extract 2-4 char segments
            for i in range(len(line)):
                for length in (2, 3, 4):
                    if i + length <= len(line):
                        segment = line[i:i + length]
                        if all('\u4e00' <= c <= '\u9fff' for c in segment):
                            word_freq[segment] += 1

        top_keywords = [w for w, _ in word_freq.most_common(5)]
        return f"日志汇总 ({len(lines)} 条): 关键词: {', '.join(top_keywords)}"
