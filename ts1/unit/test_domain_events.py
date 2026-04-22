"""
ts1/unit/test_domain_events.py — Unit tests for domain events.

Covers:
- DomainEvent (base), EventPriority, EventStatus
- EventBus: subscribe, unsubscribe, publish, publish_and_wait
- MemoryEvents: MemoryWrittenEvent, MemoryRecalledEvent, MemoryPromotedEvent,
                 MemoryExpiredEvent, MemoryDeletedEvent
- SystemEvents: RequestReceivedEvent, RequestCompletedEvent,
                 FastPathTriggeredEvent, DegradationEvent, LLMCallEvent
"""

import asyncio
import uuid
from datetime import datetime, timezone
from typing import List

import pytest

from memory_service.domain.events.base import DomainEvent, EventPriority, EventStatus
from memory_service.domain.events.event_bus import EventBus, get_event_bus
from memory_service.domain.events.memory_events import (
    MemoryWrittenEvent,
    MemoryRecalledEvent,
    MemoryPromotedEvent,
    MemoryExpiredEvent,
    MemoryDeletedEvent,
)
from memory_service.domain.events.system_events import (
    RequestReceivedEvent,
    RequestCompletedEvent,
    FastPathTriggeredEvent,
    DegradationEvent,
    LLMCallEvent,
)


# ============================================================
# DomainEvent (base)
# ============================================================

class TestDomainEvent:
    def test_construction_defaults(self):
        de = DomainEvent()
        assert isinstance(de.event_id, uuid.UUID)
        assert de.event_type == ""
        assert isinstance(de.timestamp, datetime)
        assert de.payload == {}
        assert de.metadata == {}

    def test_construction_custom(self):
        de = DomainEvent(
            event_type="test_event",
            payload={"key": "val"},
            metadata={"meta": 1},
        )
        assert de.event_type == "test_event"
        assert de.payload == {"key": "val"}
        assert de.metadata == {"meta": 1}

    def test_to_dict(self):
        de = DomainEvent(event_type="evt", payload={"a": 1})
        d = de.to_dict()
        assert isinstance(d["event_id"], str)
        assert d["event_type"] == "evt"
        assert d["payload"] == {"a": 1}
        assert isinstance(d["timestamp"], str)  # ISO format

    def test_unique_ids(self):
        a = DomainEvent()
        b = DomainEvent()
        assert a.event_id != b.event_id


class TestEventPriority:
    def test_values(self):
        assert EventPriority.LOW.value == "low"
        assert EventPriority.NORMAL.value == "normal"
        assert EventPriority.HIGH.value == "high"
        assert EventPriority.CRITICAL.value == "critical"


class TestEventStatus:
    def test_values(self):
        assert EventStatus.PENDING.value == "pending"
        assert EventStatus.PROCESSING.value == "processing"
        assert EventStatus.COMPLETED.value == "completed"
        assert EventStatus.FAILED.value == "failed"


# ============================================================
# EventBus
# ============================================================

class TestEventBus:
    @pytest.fixture
    def bus(self):
        return EventBus()

    def test_subscribe_adds_handler(self, bus):
        calls = []

        async def handler(event):
            calls.append(event)

        bus.subscribe("test_type", handler)
        assert handler in bus._subscribers["test_type"]

    def test_subscribe_no_duplicate(self, bus):
        async def handler(event):
            pass

        bus.subscribe("t", handler)
        bus.subscribe("t", handler)
        assert len(bus._subscribers["t"]) == 1

    def test_unsubscribe(self, bus):
        async def handler(event):
            pass

        bus.subscribe("t", handler)
        bus.unsubscribe("t", handler)
        assert handler not in bus._subscribers.get("t", [])

    @pytest.mark.asyncio
    async def test_publish_and_wait_invokes_handlers(self, bus):
        results = []

        async def handler(event):
            results.append(event.event_type)

        bus.subscribe("my_event", handler)
        evt = DomainEvent(event_type="my_event")
        await bus.publish_and_wait(evt)
        assert results == ["my_event"]

    @pytest.mark.asyncio
    async def test_publish_and_wait_multiple_handlers(self, bus):
        results = []

        async def h1(event):
            results.append("h1")

        async def h2(event):
            results.append("h2")

        bus.subscribe("multi", h1)
        bus.subscribe("multi", h2)
        await bus.publish_and_wait(DomainEvent(event_type="multi"))
        assert set(results) == {"h1", "h2"}

    @pytest.mark.asyncio
    async def test_publish_and_wait_no_handlers(self, bus):
        # Should not raise
        await bus.publish_and_wait(DomainEvent(event_type="nonexistent"))

    @pytest.mark.asyncio
    async def test_publish_fire_and_forget(self, bus):
        results = []

        async def handler(event):
            results.append(event.event_type)

        bus.subscribe("fire", handler)
        evt = DomainEvent(event_type="fire")
        await bus.publish(evt)
        # Give the task a moment to execute
        await asyncio.sleep(0.1)
        assert results == ["fire"]

    @pytest.mark.asyncio
    async def test_handler_exception_does_not_crash_publish_and_wait(self, bus):
        async def bad_handler(event):
            raise RuntimeError("boom")

        async def good_handler(event):
            pass

        bus.subscribe("err", bad_handler)
        bus.subscribe("err", good_handler)
        # Should not raise even though one handler fails
        await bus.publish_and_wait(DomainEvent(event_type="err"))


class TestGetEventBus:
    def test_returns_event_bus(self):
        bus = get_event_bus()
        assert isinstance(bus, EventBus)


# ============================================================
# Memory Events
# ============================================================

class TestMemoryWrittenEvent:
    def test_event_type_auto_set(self):
        evt = MemoryWrittenEvent(memory_id="m1", namespace="ns", content_preview="preview")
        assert evt.event_type == "memory_written"

    def test_fields(self):
        evt = MemoryWrittenEvent(
            memory_id="m1",
            namespace="ns1",
            memory_type="short_term",
            content_preview="hello",
            agent_id="a1",
        )
        assert evt.memory_id == "m1"
        assert evt.namespace == "ns1"
        assert evt.memory_type == "short_term"
        assert evt.content_preview == "hello"
        assert evt.agent_id == "a1"


class TestMemoryRecalledEvent:
    def test_event_type_auto_set(self):
        evt = MemoryRecalledEvent(query="test")
        assert evt.event_type == "memory_recalled"

    def test_none_lists_initialized(self):
        evt = MemoryRecalledEvent()
        assert evt.memory_ids == []
        assert evt.recall_layers == []

    def test_fields(self):
        evt = MemoryRecalledEvent(
            memory_ids=["m1", "m2"],
            query="q",
            namespace="ns",
            recall_layers=["short_term"],
            hit_count=5,
            latency_ms=42.5,
        )
        assert evt.memory_ids == ["m1", "m2"]
        assert evt.hit_count == 5
        assert evt.latency_ms == 42.5


class TestMemoryPromotedEvent:
    def test_event_type(self):
        evt = MemoryPromotedEvent(source_id="s1", target_layer="long_term_vector")
        assert evt.event_type == "memory_promoted"

    def test_fields(self):
        evt = MemoryPromotedEvent(
            source_id="s1",
            target_layer="long_term_vector",
            source_layer="mid_term",
            promotion_reason="high importance",
            confidence_score=0.9,
        )
        assert evt.confidence_score == 0.9
        assert evt.promotion_reason == "high importance"


class TestMemoryExpiredEvent:
    def test_event_type(self):
        evt = MemoryExpiredEvent(memory_id="m1", ttl_seconds=3600)
        assert evt.event_type == "memory_expired"

    def test_fields(self):
        evt = MemoryExpiredEvent(
            memory_id="m1",
            memory_type="short_term",
            ttl_seconds=3600,
            expired_at="2026-01-01T00:00:00",
        )
        assert evt.ttl_seconds == 3600
        assert evt.expired_at == "2026-01-01T00:00:00"


class TestMemoryDeletedEvent:
    def test_event_type(self):
        evt = MemoryDeletedEvent(memory_id="m1")
        assert evt.event_type == "memory_deleted"

    def test_fields(self):
        evt = MemoryDeletedEvent(
            memory_id="m1",
            namespace="ns1",
            deletion_reason="expired",
        )
        assert evt.deletion_reason == "expired"


# ============================================================
# System Events
# ============================================================

class TestRequestReceivedEvent:
    def test_event_type(self):
        evt = RequestReceivedEvent(request_id="r1")
        assert evt.event_type == "request_received"

    def test_fields(self):
        evt = RequestReceivedEvent(
            request_id="r1",
            query="what?",
            namespace="ns",
            agent_id="a1",
            request_type="query",
        )
        assert evt.query == "what?"
        assert evt.request_type == "query"


class TestRequestCompletedEvent:
    def test_event_type(self):
        evt = RequestCompletedEvent(request_id="r1")
        assert evt.event_type == "request_completed"

    def test_fields(self):
        evt = RequestCompletedEvent(
            request_id="r1",
            route="fast_path",
            latency_ms=50.0,
            success=True,
            error_message=None,
        )
        assert evt.route == "fast_path"
        assert evt.latency_ms == 50.0
        assert evt.success is True


class TestFastPathTriggeredEvent:
    def test_event_type(self):
        evt = FastPathTriggeredEvent(request_id="r1")
        assert evt.event_type == "fast_path_triggered"

    def test_fields(self):
        evt = FastPathTriggeredEvent(
            request_id="r1",
            query_preview="short query",
            cache_hit=True,
        )
        assert evt.cache_hit is True


class TestDegradationEvent:
    def test_event_type(self):
        evt = DegradationEvent(degraded_component="redis")
        assert evt.event_type == "degradation_event"

    def test_fields(self):
        evt = DegradationEvent(
            degraded_component="redis",
            reason="connection refused",
            fallback_used=True,
            request_id="r1",
        )
        assert evt.fallback_used is True


class TestLLMCallEvent:
    def test_event_type(self):
        evt = LLMCallEvent(adapter_type="openai")
        assert evt.event_type == "llm_call"

    def test_fields(self):
        evt = LLMCallEvent(
            adapter_type="openai",
            model="gpt-4",
            prompt_tokens=100,
            completion_tokens=50,
            latency_ms=1200.0,
        )
        assert evt.model == "gpt-4"
        assert evt.prompt_tokens == 100
        assert evt.completion_tokens == 50
        assert evt.latency_ms == 1200.0
