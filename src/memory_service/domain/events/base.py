from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
import uuid
from typing import Dict

"""Domain event base primitives.

- DomainEvent: base dataclass for all domain events
- EventPriority: priority levels for internal processing hints
- EventStatus: lifecycle status for events
"""


@dataclass
class DomainEvent:
    """Base class for domain events.

    - event_id: unique identifier (UUID)
    - event_type: string descriptor of the event type
    - timestamp: event creation time (UTC)
    - payload: additional event data
    - metadata: contextual metadata
    """

    event_id: uuid.UUID = field(default_factory=uuid.uuid4)
    event_type: str = ""
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    payload: Dict = field(default_factory=dict)
    metadata: Dict = field(default_factory=dict)

    def to_dict(self) -> Dict:
        data = asdict(self)
        # Normalize types for serialization
        data["event_id"] = str(data["event_id"])
        if isinstance(data.get("timestamp"), datetime):
            data["timestamp"] = data["timestamp"].isoformat()
        return data

    # Allow easy stringification for debugging/logging
    def __repr__(self) -> str:  # pragma: no cover
        return f"DomainEvent(type={self.event_type}, id={self.event_id})"


class EventPriority(Enum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"


class EventStatus(Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
