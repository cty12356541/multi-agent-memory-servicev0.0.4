"""Expired data cleanup worker"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Dict, Any, List

from memory_service.workers.base import BaseWorker
from memory_service.stores import PostgresMidTermLogStore

logger = logging.getLogger(__name__)


class ExpiredDataCleanupWorker(BaseWorker):
    """Cleans up expired mid-term logs and related data."""

    def __init__(self, redis_store, postgres_log_store: PostgresMidTermLogStore, config: Dict[str, Any]):
        super().__init__(name="ExpiredDataCleanupWorker", interval_seconds=config.get("cleanup_interval_seconds", 3600))
        self.redis_store = redis_store  # not used in this simplified cleanup
        self.postgres_log_store = postgres_log_store
        self.config = config
        self.retention_days = int(config.get("retention_days", 30))
        self.batch_size = int(config.get("cleanup_batch_size", 100))

    async def run_once(self) -> None:
        try:
            # Determine cutoff time
            cutoff = datetime.utcnow() - timedelta(days=self.retention_days)

            # Fetch recent events to inspect for age (best-effort)
            events = await self.postgres_log_store.query(filters={}, limit=self.batch_size, offset=0, order_by="timestamp DESC")
            to_delete: List[str] = []
            for e in events:
                ts = getattr(e, "timestamp", None) or getattr(e, "created_at", None)
                if ts is not None and ts < cutoff:
                    to_delete.append(e.event_id)
                if len(to_delete) >= self.batch_size:
                    break

            if not to_delete:
                return

            # Delete in batches
            for event_id in to_delete:
                try:
                    await self.postgres_log_store.delete("mid_term_logs", event_id)  # type: ignore[arg-type]
                except Exception:
                    logger.exception(f"Failed to delete expired event {event_id}")

            logger.info(f"ExpiredDataCleanupWorker removed {len(to_delete)} events older than {cutoff.isoformat()}")
        except Exception:
            logger.exception("ExpiredDataCleanupWorker encountered an error during run_once")
