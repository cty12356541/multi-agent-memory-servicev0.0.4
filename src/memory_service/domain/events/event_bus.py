from __future__ import annotations

import asyncio
import logging
from typing import Any, Awaitable, Callable, Dict, List, Optional

from memory_service.domain.events.base import DomainEvent

logger = logging.getLogger(__name__)

EventHandler = Callable[[DomainEvent], Awaitable[None]]


class EventBus:
    """Simple asynchronous event bus with fire-and-forget publish and awaitable publish."""

    def __init__(self) -> None:
        # Map event_type (str) -> list of async handlers
        self._subscribers: Dict[str, List[EventHandler]] = {}

    def subscribe(self, event_type: str, handler: EventHandler) -> None:
        if event_type not in self._subscribers:
            self._subscribers[event_type] = []
        if handler not in self._subscribers[event_type]:
            self._subscribers[event_type].append(handler)
        logger.debug("Subscribed handler %s to event_type=%s", handler, event_type)

    def unsubscribe(self, event_type: str, handler: EventHandler) -> None:
        handlers = self._subscribers.get(event_type, [])
        if handler in handlers:
            handlers.remove(handler)
            logger.debug("Unsubscribed handler %s from event_type=%s", handler, event_type)

    def _get_handlers(self, event: DomainEvent) -> List[EventHandler]:
        return list(self._subscribers.get(event.event_type, []))

    async def publish(self, event: DomainEvent) -> None:
        """Fire-and-forget publish. Handlers are scheduled but not awaited."""
        handlers = self._get_handlers(event)
        if not handlers:
            return
        logger.info("Publishing event_type=%s (id=%s)", event.event_type, event.event_id)
        for handler in handlers:
            try:
                asyncio.create_task(self._invoke_handler(handler, event))
            except Exception as e:  # pragma: no cover
                logger.exception("Error scheduling handler for event_type=%s: %s", event.event_type, e)

    async def publish_and_wait(self, event: DomainEvent) -> None:
        """Publish and await completion of all handlers for this event."""
        handlers = self._get_handlers(event)
        if not handlers:
            return
        tasks = [self._invoke_handler(h, event) for h in handlers]
        logger.info("Publishing (wait) event_type=%s (id=%s)", event.event_type, event.event_id)
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for idx, res in enumerate(results):
            if isinstance(res, Exception):
                logger.exception("Error in handler %s for event_type=%s: %s", handlers[idx], event.event_type, res)

    async def _invoke_handler(self, handler: EventHandler, event: DomainEvent) -> None:
        try:
            await handler(event)
        except Exception:
            # Do not crash the publish pipeline; log and continue
            logger.exception("Handler raised exception for event_type=%s", event.event_type)


# Global singleton
_GLOBAL_EVENT_BUS: Optional[EventBus] = None


def get_event_bus() -> EventBus:
    global _GLOBAL_EVENT_BUS
    if _GLOBAL_EVENT_BUS is None:
        _GLOBAL_EVENT_BUS = EventBus()
    return _GLOBAL_EVENT_BUS
