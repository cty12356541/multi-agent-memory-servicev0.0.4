"""Confidence and related score VO types with validation and utility helpers."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from functools import total_ordering


@dataclass(frozen=True)
@total_ordering
class Confidence:
    value: float

    # Threshold constants (can be overridden by config in the future)
    LOW_THRESHOLD: float = 0.25
    MEDIUM_THRESHOLD: float = 0.65
    HIGH_THRESHOLD: float = 0.90

    def __post_init__(self) -> None:
        if not (0.0 <= self.value <= 1.0):
            raise ValueError("Confidence must be between 0.0 and 1.0 (inclusive)")

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, Confidence):
            return NotImplemented
        return self.value < other.value

    def to_dict(self) -> dict:
        return {"value": self.value}

    @classmethod
    def from_dict(cls, d: dict) -> "Confidence":
        return cls(d["value"])

    def categorize(self) -> str:
        if self.value >= self.HIGH_THRESHOLD:
            return "high"
        if self.value >= self.MEDIUM_THRESHOLD:
            return "medium"
        if self.value >= self.LOW_THRESHOLD:
            return "low"
        return "very_low"


@dataclass(frozen=True)
class ImportanceScore:
    value: float

    PROMOTION_THRESHOLD: float = 0.65

    def __post_init__(self) -> None:
        if not (0.0 <= self.value <= 1.0):
            raise ValueError("ImportanceScore must be between 0.0 and 1.0 (inclusive)")

    def to_dict(self) -> dict:
        return {"value": self.value}

    @classmethod
    def from_dict(cls, d: dict) -> "ImportanceScore":
        return cls(d["value"])

    def should_promote(self) -> bool:
        return self.value >= self.PROMOTION_THRESHOLD


@dataclass(frozen=True)
class RelevanceScore:
    value: float

    def __post_init__(self) -> None:
        if not (0.0 <= self.value <= 1.0):
            raise ValueError("RelevanceScore must be between 0.0 and 1.0 (inclusive)")

    def to_dict(self) -> dict:
        return {"value": self.value}

    @classmethod
    def from_dict(cls, d: dict) -> "RelevanceScore":
        return cls(d["value"])
