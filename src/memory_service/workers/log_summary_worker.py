"""Log Summary background worker"""
from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Dict, Any, List

from memory_service.workers.base import BaseWorker
from memory_service.domain.entities import MidTermLogEvent, create_memory_block
from memory_service.core.constants import MemoryType
from memory_service.stores import PostgresMidTermLogStore

logger = logging.getLogger(__name__)


class LogSummaryWorker(BaseWorker):
    """Aggregate recent logs per session/agent and summarize using LLM."""

    def __init__(self, postgres_log_store: PostgresMidTermLogStore, llm_adapter, config: Dict[str, Any]):
        interval = config.get("log_summary_interval_seconds", config.get("log_summary_scan_interval_seconds", 600))
        super().__init__(name="LogSummaryWorker", interval_seconds=interval)
        self.postgres_log_store = postgres_log_store
        self.llm_adapter = llm_adapter
        self.config = config
        self.min_events = int(config.get("log_summary_min_events", 5))
        self.window_minutes = int(config.get("log_summary_window_hours", 24)) * 60

    async def run_once(self) -> None:
        try:
            # 1. Fetch recent logs (best-effort by recency)
            limit = int(self.config.get("log_summary_list_recent_limit", 1000))
            logs: List[MidTermLogEvent] = await self.postgres_log_store.query(
                filters={"order_by": "timestamp DESC"},
                limit=limit,
                offset=0,
            )

            # 2. Group by session (task_id) and agent_id
            groups = defaultdict(list)
            for log in logs:
                key = (log.task_id, log.agent_id)
                groups[key].append(log)

            # 3. For groups with enough events, generate summaries
            for (task_id, agent_id), items in groups.items():
                if len(items) < self.min_events:
                    continue

                # Concatenate contents
                contents = "\n".join([getattr(it, "content", "") for it in items if getattr(it, "content", None)])

                # Call LLM to summarize
                messages = [
                    {"role": "system", "content": "你是一个日志摘要助手，将一组日志聚合成简短摘要。"},
                    {"role": "user", "content": contents},
                ]
                resp = await self.llm_adapter.generate(messages, max_tokens=500)
                summary = resp.content if hasattr(resp, "content") else str(resp)

                # 4. Create MidTermLogEvent with summary and persists
                summary_event = create_memory_block(
                    MemoryType.MID_TERM_LOG,
                    summary,
                    title=f"log_summary_{task_id}_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
                    event_type="log_summary",
                    metadata={"sampled_group": (task_id, agent_id)},
                )
                # Use the log store to append the summary event
                await self.postgres_log_store.append(summary_event)  # type: ignore[arg-type]

        except Exception:
            logger.exception("LogSummaryWorker encountered an error during run_once")
