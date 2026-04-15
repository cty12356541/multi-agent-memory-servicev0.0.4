from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from memory_service.core.constants import MemoryType


class RetentionPolicy:
    """Retention and TTL policy for memories."""

    def __init__(self, config: Optional[dict] = None):
        self.config = config or {}

        # Mid-term log TTL is configurable; default to 24 hours if not provided
        self.mid_term_log_ttl_seconds = int(
            self.config.get("mid_term_log_ttl_seconds", 24 * 3600)
        )

        # Short-term memories have a default TTL of 1 hour; configurable if needed
        self.short_term_ttl_seconds = int(self.config.get("short_term_ttl_seconds", 3600))

        # Cleanup settings
        self._cleanup_batch_size = int(self.config.get("cleanup_batch_size", 100))
        self._cleanup_interval_seconds = int(
            self.config.get("cleanup_interval_seconds", 3600)
        )

    def get_ttl(self, memory_type: MemoryType) -> int:
        """Return TTL in seconds for a given memory type. 0 means no TTL (never expires)."""
        if memory_type == MemoryType.SHORT_TERM:
            return self.short_term_ttl_seconds
        if memory_type == MemoryType.MID_TERM_LOG:
            return self.mid_term_log_ttl_seconds
        # Long-term memories do not expire by TTL in this policy model
        if memory_type in (
            MemoryType.LONG_TERM_VECTOR,
            MemoryType.LONG_TERM_RELATIONAL,
            MemoryType.LONG_TERM_GRAPH,
        ):
            return 0
        return 0

    def should_expire(
        self, memory_type: MemoryType, created_at: Optional[datetime], last_accessed_at: Optional[datetime]
    ) -> bool:
        """Whether a memory should be expired based on TTL and last access."""
        ttl = self.get_ttl(memory_type)
        if ttl <= 0 or created_at is None:
            return False
        now = datetime.utcnow().replace(tzinfo=timezone.utc)
        created_at_ts = created_at if created_at.tzinfo else created_at.replace(tzinfo=timezone.utc)
        age = (now - created_at_ts).total_seconds()
        return age >= ttl

    def get_cleanup_batch_size(self) -> int:
        return self._cleanup_batch_size

    def get_cleanup_interval_seconds(self) -> int:
        return self._cleanup_interval_seconds
