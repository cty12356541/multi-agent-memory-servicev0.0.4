from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from memory_service.core.constants import MemoryType, RecallLayer, DEFAULTS
from memory_service.domain.entities import MemoryBlock
@dataclass
class PromotionDecision:
    should_promote: bool
    target_layer: RecallLayer
    priority: float
    reason: str


@dataclass
class RetentionDecision:
    should_retain: bool
    ttl_remaining: int
    cleanup_eligible: bool


class PolicyEngine:
    """Composite policy engine that wires individual policies together."""

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        # Individual policy components; if not provided, they read from defaults
        self.promotion_policy = __import__(
            'memory_service.policies.promotion_policy', fromlist=['PromotionPolicy']
        ).PromotionPolicy(self.config.get("promotion", {}))
        self.retention_policy = __import__(
            'memory_service.policies.retention_policy', fromlist=['RetentionPolicy']
        ).RetentionPolicy(self.config.get("retention", {}))
        self.importance_policy = __import__(
            'memory_service.policies.importance_policy', fromlist=['ImportancePolicy']
        ).ImportancePolicy(self.config.get("importance", {}))

    def evaluate_promotion(self, memory_block: MemoryBlock, stats: Dict[str, Any]) -> PromotionDecision:
        """Evaluate whether a memory block should be promoted and where."""
        importance_score = float(stats.get("importance_score", 0.0))
        confidence = float(memory_block.confidence if hasattr(memory_block, 'confidence') else 0.0)
        event_count = int(stats.get("event_count", 0))
        time_since_creation: Optional[float] = None
        if getattr(memory_block, "created_at", None):
            now = datetime.utcnow().replace(tzinfo=timezone.utc)
            created = memory_block.created_at if memory_block.created_at.tzinfo else memory_block.created_at.replace(tzinfo=timezone.utc)
            time_since_creation = (now - created).total_seconds()

        should_promote = self.promotion_policy.should_promote(
            importance_score, confidence, event_count, time_since_creation
        )
        # Map memory type -> recall layer for promotion policy decision
        mem_type = getattr(memory_block, "memory_type", MemoryType.SHORT_TERM)
        if isinstance(mem_type, MemoryType):
            if mem_type == MemoryType.SHORT_TERM:
                source_layer = RecallLayer.SHORT_TERM
            elif mem_type == MemoryType.MID_TERM_LOG:
                source_layer = RecallLayer.MID_TERM
            elif mem_type == MemoryType.LONG_TERM_VECTOR:
                source_layer = RecallLayer.LONG_TERM_VECTOR
            elif mem_type == MemoryType.LONG_TERM_RELATIONAL:
                source_layer = RecallLayer.LONG_TERM_RELATIONAL
            elif mem_type == MemoryType.LONG_TERM_GRAPH:
                source_layer = RecallLayer.LONG_TERM_GRAPH
            else:
                source_layer = RecallLayer.SHORT_TERM
        else:
            source_layer = RecallLayer.SHORT_TERM

        target_layer = self.promotion_policy.determine_target_layer(source_layer, importance_score)
        priority = self.promotion_policy.calculate_promotion_priority(
            importance_score, confidence, (time_since_creation or 0.0) / 3600.0, event_count
        ) if should_promote else 0.0
        reason = "promote" if should_promote else "not_qualified"
        return PromotionDecision(should_promote=should_promote, target_layer=target_layer, priority=priority, reason=reason)

    def evaluate_retention(self, memory_block: MemoryBlock) -> RetentionDecision:
        """Evaluate whether a memory should be retained and its TTL status."""
        ttl = self.retention_policy.get_ttl(memory_block.memory_type)
        if memory_block.created_at is None:
            ttl_remaining = 0
            should_retain = True
        else:
            now = datetime.utcnow().replace(tzinfo=timezone.utc)
            created = memory_block.created_at if memory_block.created_at.tzinfo else memory_block.created_at.replace(tzinfo=timezone.utc)
            age = int((now - created).total_seconds())
            ttl_remaining = max(0, ttl - age)
            should_retain = (ttl == 0) or (age < ttl)

        cleanup_eligible = ttl > 0 and (not should_retain)
        return RetentionDecision(should_retain=should_retain, ttl_remaining=ttl_remaining, cleanup_eligible=cleanup_eligible)

    def evaluate_importance(self, memory_block: MemoryBlock, usage_stats: Dict[str, Any]) -> float:
        """Compute an importance score for a memory block using the ImportancePolicy."""
        access_count = int(usage_stats.get("access_count", memory_block.metadata.get("access_count", 0)))
        if memory_block.created_at:
            now = datetime.utcnow().replace(tzinfo=timezone.utc)
            created = memory_block.created_at if memory_block.created_at.tzinfo else memory_block.created_at.replace(tzinfo=timezone.utc)
            recency_hours = (now - created).total_seconds() / 3600.0
        else:
            recency_hours = usage_stats.get("recency_hours", 0.0)
        source_type = memory_block.metadata.get("source_type") if hasattr(memory_block, "metadata") else None
        has_evidence = bool(memory_block.metadata.get("evidence", False) if hasattr(memory_block, "metadata") else False) or bool(memory_block.source_refs)
        score = self.importance_policy.calculate_importance(
            memory_block.memory_type, access_count, recency_hours, source_type, has_evidence
        )
        return score

    def get_route_decision(self, query_length: int, has_keywords: bool, cache_available: bool) -> str:
        """Decide routing path: 'fast' or 'standard'."""
        enabled = bool(self.config.get("fast_path_enabled", True))
        max_len = int(self.config.get("fast_path_max_length",  DEFAULTS.get("FAST_PATH_MAX_LENGTH", 20)))
        if not enabled:
            return "standard"
        if query_length <= max_len and cache_available is True and not has_keywords:
            return "fast"
        return "standard"
