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

    def __init__(self, postgres_log_store: PostgresMidTermLogStore = None, config: Dict[str, Any] = None):
        interval = (config or {}).get("log_summary_interval_seconds", (config or {}).get("log_summary_scan_interval_seconds", 600))
        super().__init__(name="LogSummaryWorker", interval_seconds=interval)
        self.postgres_log_store = postgres_log_store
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

        except Exception:
            logger.exception("LogSummaryWorker encountered an error during run_once")

    def _generate_summary_nlp(self, contents: str) -> str:
        """Generate a simple summary using NLP heuristics (no LLM required)."""
        lines = [l.strip() for l in contents.splitlines() if l.strip()]
        if not lines:
            return "Empty log"

        total_chars = sum(len(l) for l in lines)
        if total_chars < 100:
            return contents

        entities = set()
        keywords = set()

        for line in lines:
            words = line.split()
            for i, word in enumerate(words):
                word = word.strip(".,!?;:'\"()[]{}")
                if len(word) > 4:
                    if word[0].isupper() and word.isalpha():
                        entities.add(word)
                    if i > 0 and i < len(words) - 1:
                        keywords.add(word.lower())

        entity_summary = ", ".join(list(entities)[:5]) if entities else "无明确实体"
        keyword_summary = ", ".join(list(keywords)[:5]) if keywords else "无明确关键词"

        return f"日志汇总 ({len(lines)} 条): 主要实体: {entity_summary} | 关键词: {keyword_summary}"
