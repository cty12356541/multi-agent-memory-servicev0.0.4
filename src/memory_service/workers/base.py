"""Background worker base utilities"""
from __future__ import annotations

import asyncio
import logging
from abc import ABC, abstractmethod
from typing import Optional


logger = logging.getLogger(__name__)


class BaseWorker(ABC):
    """Abstract background worker with a simple periodic loop."""

    def __init__(self, name: str, interval_seconds: float):
        self.name = name
        self.interval = float(interval_seconds)
        self._running = False
        self._stop_event: asyncio.Event = asyncio.Event()
        self._task: Optional[asyncio.Task] = None

    async def start(self) -> None:
        """Start the worker loop."""
        if self._running:
            return
        self._running = True
        self._stop_event.clear()
        self._task = asyncio.create_task(self._loop(), name=self.name)

    async def stop(self, timeout: Optional[float] = None) -> None:
        """Gracefully stop the worker loop."""
        if not self._running:
            return
        self._stop_event.set()
        self._running = False
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=timeout)
            except asyncio.TimeoutError:
                self._task.cancel()
            finally:
                self._task = None

    @property
    def is_running(self) -> bool:
        return self._running

    @abstractmethod
    async def run_once(self) -> None:
        """One iteration of the worker's work."""
        raise NotImplementedError

    async def _loop(self) -> None:
        while self._running and not self._stop_event.is_set():
            try:
                await self.run_once()
            except Exception:
                logger.exception("Error in worker %s during run_once", self.name)
            # Wait for the next interval, unless stopped
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=self.interval)
            except asyncio.TimeoutError:
                # timeout means we should proceed to next run
                pass
        self._running = False
