"""Time window and TTL related value objects."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

# Import recall window length from core constants if available; provide a sane fallback
try:
    from memory_service.core.constants import RECALL_TIME_WINDOW_HOURS
except Exception:  # pragma: no cover - fallback for environments without the config
    RECALL_TIME_WINDOW_HOURS = 24


@dataclass(frozen=True)
class TimeWindow:
    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        if self.end < self.start:
            raise ValueError("TimeWindow end must be after or equal to start")

    @property
    def duration_seconds(self) -> float:
        return (self.end - self.start).total_seconds()

    def contains(self, moment: datetime) -> bool:
        return self.start <= moment <= self.end

    def overlaps(self, other: "TimeWindow") -> bool:
        latest_start = max(self.start, other.start)
        earliest_end = min(self.end, other.end)
        return latest_start <= earliest_end


@dataclass(frozen=True)
class TTL:
    seconds: int

    def __post_init__(self) -> None:
        if self.seconds < 0:
            raise ValueError("TTL seconds must be non-negative")

    def __str__(self) -> str:
        return self.human_readable()

    def human_readable(self) -> str:
        s = self.seconds
        days, rem = divmod(s, 86400)
        hours, rem = divmod(rem, 3600)
        minutes, seconds = divmod(rem, 60)
        if days > 0:
            return f"{days}d"
        if hours > 0:
            return f"{hours}h"
        if minutes > 0:
            return f"{minutes}m"
        return f"{seconds}s"

    def to_dict(self) -> dict:
        return {"seconds": self.seconds}

    @classmethod
    def from_dict(cls, d: dict) -> "TTL":
        return cls(d["seconds"])


@dataclass(frozen=True)
class RecallTimeWindow(TimeWindow):
    @classmethod
    def default_window(cls) -> "RecallTimeWindow":
        end = datetime.utcnow()
        start = end - timedelta(hours=RECALL_TIME_WINDOW_HOURS)
        return cls(start=start, end=end)
