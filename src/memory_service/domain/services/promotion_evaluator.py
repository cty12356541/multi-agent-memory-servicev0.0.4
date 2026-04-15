from __future__ import annotations

"""Promotion evaluator for memories.

Determines whether a memory should be promoted to long-term stores and
which target layers to push it into based on a simple importance score.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List

from memory_service.domain.entities.memory import MemoryBlock

# Local default matching the project configuration expectation
MIN_IMPORTANCE_FOR_PROMOTION = 0.65


@dataclass
class PromotionDecision:
    should_promote: bool
    target_layers: List[str]
    reason: str
    confidence: float


class PromotionEvaluator:
    """Evaluate promotion viability for a given memory block."""

    MIN_IMPORTANCE_FOR_PROMOTION = MIN_IMPORTANCE_FOR_PROMOTION

    def evaluate(self, memory_block: MemoryBlock, usage_stats: dict) -> PromotionDecision:
        # 计算记忆的简单价值分
        content_length = len(memory_block.content or "")
        access_count = int(usage_stats.get("access_count", 0))
        created_at = getattr(memory_block, "created_at", None)
        if created_at is None:
            age_hours = usage_stats.get("age_hours", 0.0)
        else:
            now = datetime.now(timezone.utc)
            delta = now - created_at if created_at.tzinfo else now - created_at.replace(tzinfo=timezone.utc)
            age_hours = delta.total_seconds() / 3600.0
        source = getattr(memory_block, "metadata", {})
        source_type = str(source.get("source", memory_block.memory_type.value))

        value = self.calculate_memory_value(content_length, access_count, age_hours, source_type)

        target_layers = self.determine_target_store(value)
        should_promote = value >= self.MIN_IMPORTANCE_FOR_PROMOTION or age_hours > 48
        reason = f"value={value:.3f}, age_hours={age_hours:.1f}, access_count={access_count}"
        confidence = min(1.0, max(0.0, value))

        return PromotionDecision(should_promote, target_layers, reason, confidence)

    def should_promote_to_long_term(self, memory_block: MemoryBlock, event_count: int, age_hours: float) -> bool:
        value = self.calculate_memory_value(len(memory_block.content or ""), event_count, age_hours, str(memory_block.metadata.get("source", memory_block.memory_type.value)))
        return value >= self.MIN_IMPORTANCE_FOR_PROMOTION or age_hours > 48

    def determine_target_store(self, importance_score: float) -> List[str]:
        if importance_score >= 0.8:
            return ["long_term_vector", "long_term_relational"]
        if importance_score >= 0.65:
            return ["long_term_vector"]
        return []

    def calculate_memory_value(self, content_length: int, access_count: int, recency_hours: float, source: str) -> float:
        length_factor = min(1.0, content_length / 1000.0)
        access_factor = min(1.0, max(0, access_count) / 50.0)
        recency_factor = max(0.0, 1.0 - (recency_hours / 720.0))  # decays over ~30 days
        source_factor = 0.2 if source else 0.0
        score = 0.4 * length_factor + 0.3 * access_factor + 0.2 * recency_factor + 0.1 * source_factor
        return round(score, 3)
