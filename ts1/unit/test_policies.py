"""
Unit tests for memory_service.policies

Covers:
- PolicyEngine: evaluate_promotion, evaluate_retention, evaluate_importance, get_route_decision
- ImportancePolicy: calculate_importance, is_high_importance, is_promotable, decay
- PromotionPolicy: should_promote, determine_target_layer, calculate_promotion_priority
- RetentionPolicy: get_ttl, should_expire, cleanup settings
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict

import pytest

from memory_service.core.constants import MemoryType, RecallLayer
from memory_service.domain.entities import MemoryBlock
from memory_service.policies.importance_policy import ImportancePolicy, MIN_IMPORTANCE_FOR_PROMOTION
from memory_service.policies.promotion_policy import PromotionPolicy
from memory_service.policies.retention_policy import RetentionPolicy
from memory_service.policies.policy_engine import PolicyEngine


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_block(
    memory_type: MemoryType = MemoryType.SHORT_TERM,
    created_at: datetime | None = None,
    confidence: float = 0.9,
    metadata: Dict[str, Any] | None = None,
    source_refs: list | None = None,
) -> MemoryBlock:
    return MemoryBlock(
        rank=1,
        memory_type=memory_type,
        title="test block",
        content="test content",
        reason="unit test",
        confidence=confidence,
        created_at=created_at,
        metadata=metadata or {},
        source_refs=source_refs or [],
    )


# ==================== ImportancePolicy ====================


class TestImportancePolicy:
    def test_calculate_importance_basic(self):
        ip = ImportancePolicy()
        score = ip.calculate_importance(
            memory_type=MemoryType.SHORT_TERM,
            access_count=10,
            recency_hours=1.0,
            source_type="user",
            has_evidence=True,
        )
        assert 0.0 <= score <= 1.0
        # Fresh, frequently accessed, user source, evidence -> should be high
        assert score >= 0.5

    def test_calculate_importance_old_no_evidence(self):
        ip = ImportancePolicy()
        score = ip.calculate_importance(
            memory_type=MemoryType.SHORT_TERM,
            access_count=0,
            recency_hours=48.0,  # 2 days old -> recency capped at 0
            source_type=None,
            has_evidence=False,
        )
        assert 0.0 <= score <= 1.0
        assert score < 0.5

    def test_is_high_importance(self):
        ip = ImportancePolicy()
        assert ip.is_high_importance(0.85) is True
        assert ip.is_high_importance(0.79) is False

    def test_is_promotable_threshold(self):
        ip = ImportancePolicy()
        assert ip.is_promotable(MIN_IMPORTANCE_FOR_PROMOTION) is True
        assert ip.is_promotable(MIN_IMPORTANCE_FOR_PROMOTION - 0.01) is False

    def test_importance_decay_factor(self):
        ip = ImportancePolicy()
        # At age 0, decay should be 1.0
        assert ip.get_importance_decay_factor(0.0) == 1.0
        # Negative age -> returns 1.0
        assert ip.get_importance_decay_factor(-1.0) == 1.0
        # Positive age decays
        decayed = ip.get_importance_decay_factor(24.0)
        assert 0.0 < decayed < 1.0

    def test_source_type_scoring(self):
        ip = ImportancePolicy()
        score_user = ip.calculate_importance(MemoryType.SHORT_TERM, 5, 0.0, "user", True)
        score_llm = ip.calculate_importance(MemoryType.SHORT_TERM, 5, 0.0, "llm_generated", True)
        # User source should score higher than LLM-generated
        assert score_user > score_llm


# ==================== PromotionPolicy ====================


class TestPromotionPolicy:
    def test_should_promote_all_criteria_met(self):
        pp = PromotionPolicy()
        result = pp.should_promote(
            importance_score=0.8,
            confidence=0.95,
            event_count=10,
            time_since_creation=100.0,
        )
        assert result is True

    def test_should_promote_low_importance_rejected(self):
        pp = PromotionPolicy()
        result = pp.should_promote(
            importance_score=0.3,
            confidence=0.95,
            event_count=10,
            time_since_creation=100.0,
        )
        assert result is False

    def test_should_promote_low_confidence_rejected(self):
        pp = PromotionPolicy()
        result = pp.should_promote(
            importance_score=0.8,
            confidence=0.5,
            event_count=10,
            time_since_creation=100.0,
        )
        assert result is False

    def test_should_promote_too_old_rejected(self):
        pp = PromotionPolicy({"promotion_max_age_seconds": 3600})
        result = pp.should_promote(
            importance_score=0.8,
            confidence=0.95,
            event_count=10,
            time_since_creation=7200.0,  # 2 hours, exceeds 1h max
        )
        assert result is False

    def test_determine_target_layer_short_to_mid(self):
        pp = PromotionPolicy()
        result = pp.determine_target_layer(RecallLayer.SHORT_TERM, 0.7)
        assert result == RecallLayer.MID_TERM

    def test_determine_target_layer_short_stays(self):
        pp = PromotionPolicy()
        result = pp.determine_target_layer(RecallLayer.SHORT_TERM, 0.3)
        assert result == RecallLayer.SHORT_TERM

    def test_determine_target_layer_mid_to_long(self):
        pp = PromotionPolicy()
        result = pp.determine_target_layer(RecallLayer.MID_TERM, 0.9)
        assert result == RecallLayer.LONG_TERM_VECTOR

    def test_determine_target_layer_mid_stays(self):
        pp = PromotionPolicy()
        result = pp.determine_target_layer(RecallLayer.MID_TERM, 0.5)
        assert result == RecallLayer.MID_TERM

    def test_calculate_promotion_priority_range(self):
        pp = PromotionPolicy()
        priority = pp.calculate_promotion_priority(0.8, 0.9, 2.0, 5)
        assert 0.0 <= priority <= 1.0

    def test_calculate_promotion_priority_higher_with_higher_inputs(self):
        pp = PromotionPolicy()
        p_high = pp.calculate_promotion_priority(0.9, 0.95, 1.0, 15)
        p_low = pp.calculate_promotion_priority(0.3, 0.5, 20.0, 1)
        assert p_high > p_low


# ==================== RetentionPolicy ====================


class TestRetentionPolicy:
    def test_ttl_short_term(self):
        rp = RetentionPolicy()
        assert rp.get_ttl(MemoryType.SHORT_TERM) == 3600

    def test_ttl_mid_term(self):
        rp = RetentionPolicy()
        assert rp.get_ttl(MemoryType.MID_TERM_LOG) == 24 * 3600

    def test_ttl_long_term_is_zero(self):
        rp = RetentionPolicy()
        assert rp.get_ttl(MemoryType.LONG_TERM_VECTOR) == 0
        assert rp.get_ttl(MemoryType.LONG_TERM_RELATIONAL) == 0
        assert rp.get_ttl(MemoryType.LONG_TERM_GRAPH) == 0

    def test_custom_ttl(self):
        rp = RetentionPolicy({"short_term_ttl_seconds": 7200})
        assert rp.get_ttl(MemoryType.SHORT_TERM) == 7200

    def test_should_expire_expired(self):
        rp = RetentionPolicy({"short_term_ttl_seconds": 1})
        old = datetime.utcnow().replace(tzinfo=timezone.utc) - timedelta(seconds=10)
        assert rp.should_expire(MemoryType.SHORT_TERM, old, None) is True

    def test_should_expire_not_expired(self):
        rp = RetentionPolicy({"short_term_ttl_seconds": 3600})
        recent = datetime.utcnow().replace(tzinfo=timezone.utc) - timedelta(seconds=10)
        assert rp.should_expire(MemoryType.SHORT_TERM, recent, None) is False

    def test_should_expire_long_term_never(self):
        rp = RetentionPolicy()
        old = datetime.utcnow().replace(tzinfo=timezone.utc) - timedelta(days=365)
        assert rp.should_expire(MemoryType.LONG_TERM_VECTOR, old, None) is False

    def test_should_expire_no_created_at(self):
        rp = RetentionPolicy()
        assert rp.should_expire(MemoryType.SHORT_TERM, None, None) is False

    def test_cleanup_settings(self):
        rp = RetentionPolicy({"cleanup_batch_size": 50, "cleanup_interval_seconds": 1800})
        assert rp.get_cleanup_batch_size() == 50
        assert rp.get_cleanup_interval_seconds() == 1800


# ==================== PolicyEngine ====================


class TestPolicyEngine:
    def test_evaluate_promotion_qualified(self):
        engine = PolicyEngine()
        block = _make_block(
            memory_type=MemoryType.SHORT_TERM,
            created_at=datetime.utcnow().replace(tzinfo=timezone.utc),
        )
        stats = {"importance_score": 0.8, "event_count": 10}
        decision = engine.evaluate_promotion(block, stats)
        assert decision.should_promote is True
        assert decision.target_layer in (RecallLayer.MID_TERM, RecallLayer.SHORT_TERM)
        assert decision.priority > 0.0
        assert decision.reason == "promote"

    def test_evaluate_promotion_not_qualified(self):
        engine = PolicyEngine()
        block = _make_block(
            memory_type=MemoryType.SHORT_TERM,
            created_at=datetime.utcnow().replace(tzinfo=timezone.utc),
            confidence=0.1,
        )
        stats = {"importance_score": 0.1, "event_count": 0}
        decision = engine.evaluate_promotion(block, stats)
        assert decision.should_promote is False
        assert decision.reason == "not_qualified"
        assert decision.priority == 0.0

    def test_evaluate_retention_fresh(self):
        engine = PolicyEngine()
        block = _make_block(
            memory_type=MemoryType.SHORT_TERM,
            created_at=datetime.utcnow().replace(tzinfo=timezone.utc),
        )
        decision = engine.evaluate_retention(block)
        assert decision.should_retain is True
        assert decision.ttl_remaining > 0
        assert decision.cleanup_eligible is False

    def test_evaluate_retention_no_created_at(self):
        engine = PolicyEngine()
        block = _make_block(memory_type=MemoryType.SHORT_TERM, created_at=None)
        decision = engine.evaluate_retention(block)
        assert decision.should_retain is True

    def test_evaluate_retention_long_term(self):
        engine = PolicyEngine()
        block = _make_block(
            memory_type=MemoryType.LONG_TERM_VECTOR,
            created_at=datetime.utcnow().replace(tzinfo=timezone.utc),
        )
        decision = engine.evaluate_retention(block)
        assert decision.should_retain is True
        assert decision.cleanup_eligible is False  # TTL=0 means never eligible

    def test_evaluate_importance(self):
        engine = PolicyEngine()
        block = _make_block(
            memory_type=MemoryType.SHORT_TERM,
            created_at=datetime.utcnow().replace(tzinfo=timezone.utc),
            metadata={"source_type": "user", "access_count": 5},
            source_refs=["ref1"],
        )
        score = engine.evaluate_importance(block, {"access_count": 10})
        assert 0.0 <= score <= 1.0

    def test_get_route_decision_fast(self):
        engine = PolicyEngine()
        result = engine.get_route_decision(
            query_length=10, has_keywords=False, cache_available=True
        )
        assert result == "fast"

    def test_get_route_decision_standard_has_keywords(self):
        engine = PolicyEngine()
        result = engine.get_route_decision(
            query_length=10, has_keywords=True, cache_available=True
        )
        assert result == "standard"

    def test_get_route_decision_standard_long_query(self):
        engine = PolicyEngine()
        result = engine.get_route_decision(
            query_length=100, has_keywords=False, cache_available=True
        )
        assert result == "standard"

    def test_get_route_decision_disabled(self):
        engine = PolicyEngine({"fast_path_enabled": False})
        result = engine.get_route_decision(
            query_length=5, has_keywords=False, cache_available=True
        )
        assert result == "standard"
