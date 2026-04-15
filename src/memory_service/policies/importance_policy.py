from __future__ import annotations

import math
from typing import Optional

from memory_service.core.constants import MemoryType

MIN_IMPORTANCE_FOR_PROMOTION = 0.65  # default fallback if config not provided


class ImportancePolicy:
    """Compute and interpret importance scores for memories."""

    def __init__(self, config: Optional[dict] = None):
        self.config = config or {}
        # Optional override of decay factor and edge case tweaks
        self._decay_constant = float(self.config.get("decay_constant_hours", 24.0))

    def calculate_importance(
        self,
        memory_type: MemoryType,
        access_count: int,
        recency_hours: float,
        source_type: Optional[str],
        has_evidence: bool,
    ) -> float:
        """Weighted importance score in range [0,1]."""
        # Recency score: newer is higher priority
        recency = max(0.0, min(1.0, 1.0 - (recency_hours / 24.0)))

        # Access frequency score
        access = max(0.0, min(1.0, access_count / 20.0))

        # Source type score
        src = 0.5
        if source_type:
            s = str(source_type).lower()
            if "user" in s:
                src = 0.8
            elif "system" in s:
                src = 0.7
            elif "llm" in s or "llm_generated" in s:
                src = 0.4
            else:
                src = 0.6

        # Evidence bonus
        evidence = 0.8 if has_evidence else 0.2

        # Weighted sum: recency(0.3) + access(0.2) + source(0.2) + evidence(0.3)
        score = 0.3 * recency + 0.2 * access + 0.2 * src + 0.3 * evidence
        return max(0.0, min(1.0, score))

    def is_high_importance(self, score: float) -> bool:
        return score >= 0.8

    def is_promotable(self, score: float) -> bool:
        return score >= MIN_IMPORTANCE_FOR_PROMOTION

    def get_importance_decay_factor(self, age_hours: float) -> float:
        # Exponential decay relative to a 24-hour timescale
        return math.exp(-age_hours / self._decay_constant) if age_hours >= 0 else 1.0
