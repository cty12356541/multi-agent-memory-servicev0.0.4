from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from memory_service.domain.events.base import DomainEvent

"""System domain events definitions.

- RequestReceivedEvent: when a request enters the system
- RequestCompletedEvent: when a request finishes
- FastPathTriggeredEvent: when fast path is selected
- DegradationEvent: when system degradation triggers a fallback
- LLMCallEvent: when a LLM call is made
"""


@dataclass
class RequestReceivedEvent(DomainEvent):
    request_id: str = ""
    query: str = ""
    namespace: str = ""
    agent_id: str = ""
    request_type: str = ""

    def __post_init__(self):
        self.event_type = "request_received"


@dataclass
class RequestCompletedEvent(DomainEvent):
    request_id: str = ""
    route: str = ""
    latency_ms: float = 0.0
    success: bool = True
    error_message: Optional[str] = None

    def __post_init__(self):
        self.event_type = "request_completed"


@dataclass
class FastPathTriggeredEvent(DomainEvent):
    request_id: str = ""
    query_preview: str = ""
    cache_hit: bool = False

    def __post_init__(self):
        self.event_type = "fast_path_triggered"


@dataclass
class DegradationEvent(DomainEvent):
    degraded_component: str = ""
    reason: str = ""
    fallback_used: bool = False
    request_id: str = ""

    def __post_init__(self):
        self.event_type = "degradation_event"


@dataclass
class LLMCallEvent(DomainEvent):
    adapter_type: str = ""
    model: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: float = 0.0

    def __post_init__(self):
        self.event_type = "llm_call"
