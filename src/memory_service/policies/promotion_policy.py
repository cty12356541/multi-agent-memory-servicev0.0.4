from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Optional

from memory_service.core.constants import DEFAULTS, MemoryType, RecallLayer


class PromotionPolicy:
    """Promotion policy logic for memory blocks."""

    def __init__(self, config: Optional[dict] = None):
        self.config = config or {}
        # Thresholds with sensible defaults derived from DEFAULTS
        self.min_importance_for_promotion = self.config.get(
            "min_importance_for_promotion", DEFAULTS.get("MIN_IMPORTANCE_FOR_PROMOTION", 0.65)
        )
        self.min_confidence_for_promotion = self.config.get(
            "min_confidence_for_promotion",
            DEFAULTS.get("FAST_PATH_MIN_CONFIDENCE", 0.9),
        )
        self.min_event_count_for_promotion = self.config.get(
            "min_event_count_for_promotion", self.config.get("min_referenced_count", 5)
        )
        # Optional maximum age (seconds) for content eligible for promotion
        self.promotion_max_age_seconds = self.config.get(
            "promotion_max_age_seconds", 24 * 3600
        )

    def should_promote(
        self,
        importance_score: float,
        confidence: float,
        event_count: int,
        time_since_creation: Optional[float],
    ) -> bool:
        """Return whether a memory block should be promoted based on thresholds."""
        if importance_score < self.min_importance_for_promotion:
            return False
        if confidence < self.min_confidence_for_promotion:
            return False
        if event_count < self.min_event_count_for_promotion:
            return False
        if time_since_creation is not None and self.promotion_max_age_seconds > 0:
            if time_since_creation > self.promotion_max_age_seconds:
                return False
        return True

    def determine_target_layer(self, source_layer: RecallLayer, importance_score: float) -> RecallLayer:
        """Decide target recall layer based on current layer and importance."""
        if source_layer == RecallLayer.SHORT_TERM:
            return RecallLayer.MID_TERM if importance_score >= 0.5 else RecallLayer.SHORT_TERM
        if source_layer == RecallLayer.MID_TERM:
            return RecallLayer.LONG_TERM_VECTOR if importance_score >= 0.8 else RecallLayer.MID_TERM
        # If already in long-term layers, keep as is
        return source_layer

    def calculate_promotion_priority(
        self, importance: float, confidence: float, age_hours: float, access_count: int
    ) -> float:
        """Compute a priority score for promotion queue ordering.

        We blend four factors with fixed weights to produce a sortable score.
        - importance: 0..1
        - confidence: 0..1
        - age_hours: recency (younger is prioritized) -> we map into [0..1] by capping at 24h
        - access_count: frequency indicator -> clipped to [0..1] by a cap
        """
        # Normalize age: younger items get higher score
        age_factor = max(0.0, min(1.0, (24.0 - min(age_hours, 24.0)) / 24.0))
        access_factor = max(0.0, min(1.0, access_count / 20.0))
        priority = 0.5 * float(importance) + 0.3 * float(confidence) + 0.1 * age_factor + 0.1 * access_factor
        # Clamp to [0,1]
        return max(0.0, min(1.0, priority))
