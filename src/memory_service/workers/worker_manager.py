"""Worker manager to run/stop multiple workers"""
from __future__ import annotations

import asyncio
from typing import List, Dict

from memory_service.workers.base import BaseWorker


class WorkerManager:
    """Registers and orchestrates background workers."""

    def __init__(self) -> None:
        self._workers: List[BaseWorker] = []

    def register(self, worker: BaseWorker) -> None:
        self._workers.append(worker)

    async def start_all(self) -> None:
        # Start all workers concurrently
        await asyncio.gather(*(w.start() for w in self._workers))

    async def stop_all(self, timeout: float | int = 10.0) -> None:
        # Stop all workers gracefully
        await asyncio.gather(*(w.stop(timeout=timeout) for w in self._workers))

    def get_status(self) -> Dict[str, bool]:
        return {w.name: w.is_running for w in self._workers}
