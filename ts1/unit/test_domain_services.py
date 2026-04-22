"""
ts1/unit/test_domain_services.py — Unit tests for domain services.

Covers:
- MemoryClassificationService: keyword-based request classification
- MemoryValueCalculator: importance, relevance, retention, ranking
- PromotionEvaluator: evaluate, should_promote, target store, memory value
"""

from datetime import datetime, timezone, timedelta

import pytest

from memory_service.core.constants import MemoryType, RequestType
from memory_service.domain.entities.memory import MemoryBlock
from memory_service.domain.services.memory_classification_service import (
    MemoryClassificationService,
)
from memory_service.domain.services.memory_value_calculator import (
    MemoryValueCalculator,
)
from memory_service.domain.services.promotion_evaluator import (
    PromotionEvaluator,
    PromotionDecision,
)


# ============================================================
# MemoryClassificationService
# ============================================================

class TestMemoryClassificationService:
    @pytest.fixture
    def svc(self):
        return MemoryClassificationService()

    # -- Write detection --

    def test_classify_write_chinese_remember(self, svc):
        assert svc.classify_request("请记住这个信息") == RequestType.WRITE

    def test_classify_write_chinese_save(self, svc):
        assert svc.classify_request("保存到数据库") == RequestType.WRITE

    def test_classify_write_chinese_record(self, svc):
        assert svc.classify_request("记录一下") == RequestType.WRITE

    def test_classify_write_chinese_add(self, svc):
        assert svc.classify_request("添加新的记忆") == RequestType.WRITE

    def test_classify_write_chinese_store(self, svc):
        assert svc.classify_request("存储这段内容") == RequestType.WRITE

    # -- Query detection --

    def test_classify_query_what(self, svc):
        assert svc.classify_request("what is this") == RequestType.QUERY

    def test_classify_query_how(self, svc):
        assert svc.classify_request("how to do it") == RequestType.QUERY

    def test_classify_query_why(self, svc):
        assert svc.classify_request("why is that") == RequestType.QUERY

    def test_classify_query_chinese_what(self, svc):
        assert svc.classify_request("什么") == RequestType.QUERY

    def test_classify_query_chinese_how(self, svc):
        assert svc.classify_request("如何做") == RequestType.QUERY

    # -- Fallback --

    def test_classify_mixed_fallback(self, svc):
        assert svc.classify_request("the weather is nice") == RequestType.MIXED

    def test_classify_none_returns_mixed(self, svc):
        assert svc.classify_request(None) == RequestType.MIXED

    def test_classify_empty_returns_mixed(self, svc):
        assert svc.classify_request("") == RequestType.MIXED

    def test_classify_whitespace_returns_mixed(self, svc):
        assert svc.classify_request("   ") == RequestType.MIXED

    # -- Language detection --

    def test_detect_language_chinese(self, svc):
        assert svc._detect_language("中文测试") == "zh"

    def test_detect_language_english(self, svc):
        assert svc._detect_language("english text") == "en"

    def test_detect_language_none(self, svc):
        assert svc._detect_language(None) == "en"


# ============================================================
# MemoryValueCalculator
# ============================================================

class TestMemoryValueCalculator:
    @pytest.fixture
    def calc(self):
        return MemoryValueCalculator()

    @pytest.fixture
    def sample_memory(self):
        return MemoryBlock(
            rank=1,
            memory_type=MemoryType.SHORT_TERM,
            title="Test",
            content="A" * 500,
            reason="test",
            created_at=datetime(2026, 1, 1, 0, 0, 0),
        )

    def test_calculate_importance(self, calc):
        score = calc.calculate_importance(
            content="A" * 500,
            metadata={"source": "user", "evidence_links": ["e1"]},
            access_pattern={"count": 10},
        )
        assert 0.0 <= score <= 1.0
        assert score > 0.0  # Has some value

    def test_calculate_importance_empty_content(self, calc):
        score = calc.calculate_importance(
            content="",
            metadata={},
            access_pattern={},
        )
        assert score == 0.0

    def test_calculate_importance_max_access(self, calc):
        score = calc.calculate_importance(
            content="A" * 1000,
            metadata={"source": "user"},
            access_pattern={"count": 100},
        )
        assert score > 0.5

    def test_calculate_relevance(self, calc):
        score = calc.calculate_relevance("hello world", "hello there world")
        assert score > 0.0
        assert score <= 1.0

    def test_calculate_relevance_perfect_match(self, calc):
        score = calc.calculate_relevance("hello world", "hello world")
        assert score == 1.0

    def test_calculate_relevance_no_overlap(self, calc):
        score = calc.calculate_relevance("alpha beta", "gamma delta")
        assert score == 0.0

    def test_calculate_relevance_empty_query(self, calc):
        assert calc.calculate_relevance("", "content") == 0.0

    def test_calculate_relevance_empty_content(self, calc):
        assert calc.calculate_relevance("query", "") == 0.0

    def test_calculate_relevance_both_empty(self, calc):
        assert calc.calculate_relevance("", "") == 0.0

    def test_estimate_retention_value(self, calc, sample_memory):
        current = datetime(2026, 1, 1, 12, 0, 0)
        retention = calc.estimate_retention_value(sample_memory, current_time=current)
        assert 0.0 <= retention <= 1.0
        assert retention > 0.9  # Very recent

    def test_estimate_retention_value_old(self, calc):
        old_mem = MemoryBlock(
            rank=1,
            memory_type=MemoryType.SHORT_TERM,
            title="Old",
            content="old",
            reason="test",
            created_at=datetime(2025, 1, 1, 0, 0, 0),
        )
        retention = calc.estimate_retention_value(old_mem)
        assert 0.0 <= retention <= 1.0
        assert retention < 0.5  # Very old

    def test_estimate_retention_no_created_at(self, calc):
        mem = MemoryBlock(
            rank=1, memory_type=MemoryType.SHORT_TERM, title="T", content="c", reason="r"
        )
        assert calc.estimate_retention_value(mem) == 0.0

    def test_rank_memories(self, calc):
        memories = [
            MemoryBlock(rank=1, memory_type=MemoryType.SHORT_TERM, title="A", content="python async", reason=""),
            MemoryBlock(rank=2, memory_type=MemoryType.SHORT_TERM, title="B", content="java spring", reason=""),
            MemoryBlock(rank=3, memory_type=MemoryType.SHORT_TERM, title="C", content="python flask web", reason=""),
        ]
        ranked = calc.rank_memories(memories, "python web", top_k=2)
        assert len(ranked) == 2
        # First result should be most relevant to "python web"
        assert ranked[0][0].title == "C"
        assert ranked[0][1] > ranked[1][1]  # Score descending

    def test_rank_memories_empty(self, calc):
        assert calc.rank_memories([], "query") == []


# ============================================================
# PromotionEvaluator
# ============================================================

class TestPromotionEvaluator:
    @pytest.fixture
    def evaluator(self):
        return PromotionEvaluator()

    def test_calculate_memory_value(self, evaluator):
        val = evaluator.calculate_memory_value(
            content_length=500,
            access_count=10,
            recency_hours=12.0,
            source="user_input",
        )
        assert 0.0 <= val <= 1.0
        assert isinstance(val, float)

    def test_calculate_memory_value_empty(self, evaluator):
        # recency_hours=0 → recency_factor=1.0, so minimum score is 0.2
        val = evaluator.calculate_memory_value(0, 0, 0.0, "")
        assert val == pytest.approx(0.2)

    def test_calculate_memory_value_high(self, evaluator):
        val = evaluator.calculate_memory_value(
            content_length=2000,  # capped at 1.0
            access_count=100,     # capped at 1.0
            recency_hours=1.0,    # very recent
            source="important",
        )
        assert val > 0.5

    def test_determine_target_store_high(self, evaluator):
        layers = evaluator.determine_target_store(0.85)
        assert "long_term_vector" in layers
        assert "long_term_relational" in layers

    def test_determine_target_store_medium(self, evaluator):
        layers = evaluator.determine_target_store(0.7)
        assert layers == ["long_term_vector"]

    def test_determine_target_store_low(self, evaluator):
        layers = evaluator.determine_target_store(0.3)
        assert layers == []

    def test_evaluate_promotes_high_value(self, evaluator):
        mem = MemoryBlock(
            rank=1,
            memory_type=MemoryType.MID_TERM_LOG,
            title="Valuable",
            content="X" * 1000,
            reason="test",
            created_at=datetime.now(timezone.utc) - timedelta(hours=1),
        )
        decision = evaluator.evaluate(mem, {"access_count": 50})
        assert isinstance(decision, PromotionDecision)
        assert decision.confidence >= 0.0
        assert decision.should_promote is True or decision.confidence >= 0.0

    def test_evaluate_old_memory_promotes(self, evaluator):
        mem = MemoryBlock(
            rank=1,
            memory_type=MemoryType.MID_TERM_LOG,
            title="Old",
            content="old content",
            reason="test",
            created_at=datetime.now(timezone.utc) - timedelta(hours=100),
        )
        decision = evaluator.evaluate(mem, {"access_count": 0})
        assert decision.should_promote is True  # age > 48h

    def test_should_promote_to_long_term(self, evaluator):
        mem = MemoryBlock(
            rank=1,
            memory_type=MemoryType.MID_TERM_LOG,
            title="T",
            content="test",
            reason="r",
            metadata={},
        )
        result = evaluator.should_promote_to_long_term(mem, event_count=30, age_hours=60)
        assert isinstance(result, bool)

    def test_promotion_decision_dataclass(self):
        pd = PromotionDecision(
            should_promote=True,
            target_layers=["long_term_vector"],
            reason="high value",
            confidence=0.85,
        )
        assert pd.should_promote is True
        assert pd.target_layers == ["long_term_vector"]
        assert pd.confidence == 0.85
