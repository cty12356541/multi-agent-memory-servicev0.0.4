from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional
from memory_service.domain.events.base import DomainEvent

"""Memory domain events definitions.

- MemoryWrittenEvent: when new memory is persisted
- MemoryRecalledEvent: when memories are recalled for a query
- MemoryPromotedEvent: when memory is promoted to a higher tier
- MemoryExpiredEvent: when a memory expires
- MemoryDeletedEvent: when a memory is deleted
"""


@dataclass
class MemoryWrittenEvent(DomainEvent):
    memory_id: str = ""
    namespace: str = ""
    memory_type: str = ""
    content_preview: str = ""
    agent_id: str = ""

    def __post_init__(self):
        # Normalized event type
        self.event_type = "memory_written"


@dataclass
class MemoryRecalledEvent(DomainEvent):
    memory_ids: List[str] = None
    query: str = ""
    namespace: str = ""
    recall_layers: List[str] = None
    hit_count: int = 0
    latency_ms: float = 0.0

    def __post_init__(self):
        self.memory_ids = self.memory_ids or []
        self.recall_layers = self.recall_layers or []
        self.event_type = "memory_recalled"


@dataclass
class MemoryPromotedEvent(DomainEvent):
    source_id: str = ""
    target_layer: str = ""
    source_layer: str = ""
    promotion_reason: str = ""
    confidence_score: float = 0.0

    def __post_init__(self):
        self.event_type = "memory_promoted"


@dataclass
class MemoryExpiredEvent(DomainEvent):
    memory_id: str = ""
    memory_type: str = ""
    ttl_seconds: int = 0
    expired_at: Optional[str] = None  # ISO timestamp or None

    def __post_init__(self):
        self.event_type = "memory_expired"


@dataclass
class MemoryDeletedEvent(DomainEvent):
    memory_id: str = ""
    namespace: str = ""
    deletion_reason: str = ""

    def __post_init__(self):
        self.event_type = "memory_deleted"
