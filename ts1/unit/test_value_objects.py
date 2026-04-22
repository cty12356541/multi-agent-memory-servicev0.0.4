"""
ts1/unit/test_value_objects.py — Unit tests for domain value_objects.

Covers:
- Confidence, ImportanceScore, RelevanceScore (validation, ordering, categorize)
- MemoryId (creation, serialization, roundtrip)
- Namespace (validation, formatting, parsing)
- Query (from_text, language detection, type detection)
- TimeWindow, TTL, RecallTimeWindow (validation, overlap, duration)
"""

import uuid
from datetime import datetime, timedelta

import pytest

from memory_service.domain.value_objects.confidence import (
    Confidence,
    ImportanceScore,
    RelevanceScore,
)
from memory_service.domain.value_objects.memory_id import MemoryId
from memory_service.domain.value_objects.namespace import Namespace
from memory_service.domain.value_objects.query import Query
from memory_service.domain.value_objects.time_window import (
    TimeWindow,
    TTL,
    RecallTimeWindow,
)


# ============================================================
# Confidence
# ============================================================

class TestConfidence:
    def test_valid_construction(self):
        c = Confidence(0.5)
        assert c.value == 0.5

    def test_boundary_zero(self):
        c = Confidence(0.0)
        assert c.value == 0.0

    def test_boundary_one(self):
        c = Confidence(1.0)
        assert c.value == 1.0

    def test_negative_rejected(self):
        with pytest.raises(ValueError, match="0.0 and 1.0"):
            Confidence(-0.1)

    def test_above_one_rejected(self):
        with pytest.raises(ValueError, match="0.0 and 1.0"):
            Confidence(1.5)

    def test_frozen_immutability(self):
        c = Confidence(0.5)
        with pytest.raises(AttributeError):
            c.value = 0.9

    def test_ordering(self):
        assert Confidence(0.3) < Confidence(0.7)
        assert Confidence(0.9) > Confidence(0.1)
        assert Confidence(0.5) == Confidence(0.5)

    def test_categorize_high(self):
        assert Confidence(0.95).categorize() == "high"

    def test_categorize_medium(self):
        assert Confidence(0.7).categorize() == "medium"

    def test_categorize_low(self):
        assert Confidence(0.3).categorize() == "low"

    def test_categorize_very_low(self):
        assert Confidence(0.1).categorize() == "very_low"

    def test_to_dict_from_dict_roundtrip(self):
        c = Confidence(0.75)
        d = c.to_dict()
        assert d == {"value": 0.75}
        c2 = Confidence.from_dict(d)
        assert c2 == c


# ============================================================
# ImportanceScore
# ============================================================

class TestImportanceScore:
    def test_valid(self):
        imp = ImportanceScore(0.8)
        assert imp.value == 0.8

    def test_negative_rejected(self):
        with pytest.raises(ValueError):
            ImportanceScore(-0.01)

    def test_above_one_rejected(self):
        with pytest.raises(ValueError):
            ImportanceScore(1.01)

    def test_frozen(self):
        imp = ImportanceScore(0.5)
        with pytest.raises(AttributeError):
            imp.value = 1.0

    def test_should_promote_true(self):
        assert ImportanceScore(0.7).should_promote() is True

    def test_should_promote_false(self):
        assert ImportanceScore(0.5).should_promote() is False

    def test_to_dict_from_dict(self):
        imp = ImportanceScore(0.65)
        d = imp.to_dict()
        assert ImportanceScore.from_dict(d) == imp


# ============================================================
# RelevanceScore
# ============================================================

class TestRelevanceScore:
    def test_valid(self):
        rs = RelevanceScore(0.6)
        assert rs.value == 0.6

    def test_negative_rejected(self):
        with pytest.raises(ValueError):
            RelevanceScore(-1.0)

    def test_above_one_rejected(self):
        with pytest.raises(ValueError):
            RelevanceScore(2.0)

    def test_frozen(self):
        rs = RelevanceScore(0.3)
        with pytest.raises(AttributeError):
            rs.value = 0.9

    def test_to_dict_from_dict(self):
        rs = RelevanceScore(0.42)
        assert RelevanceScore.from_dict(rs.to_dict()) == rs


# ============================================================
# MemoryId
# ============================================================

class TestMemoryId:
    def test_new_generates_uuid(self):
        mid = MemoryId.new()
        assert mid.value
        # Should be a valid UUID string
        uuid.UUID(mid.value)

    def test_new_unique(self):
        a = MemoryId.new()
        b = MemoryId.new()
        assert a != b

    def test_from_string(self):
        mid = MemoryId.from_string("abc-123")
        assert mid.value == "abc-123"

    def test_str_representation(self):
        mid = MemoryId("test-id")
        assert str(mid) == "test-id"

    def test_to_dict_from_dict(self):
        mid = MemoryId("my-id")
        d = mid.to_dict()
        assert d == {"memory_id": "my-id"}
        mid2 = MemoryId.from_dict(d)
        assert mid2 == mid

    def test_frozen(self):
        mid = MemoryId("x")
        with pytest.raises(AttributeError):
            mid.value = "y"


# ============================================================
# Namespace (domain value_object)
# ============================================================

class TestNamespace:
    def test_valid_construction(self):
        ns = Namespace(tenant_id="t1", workspace_id="ws1", agent_name="a1")
        assert ns.tenant_id == "t1"
        assert ns.workspace_id == "ws1"
        assert ns.agent_name == "a1"
        assert ns.team_id is None

    def test_with_team(self):
        ns = Namespace(tenant_id="t1", workspace_id="ws1", agent_name="a1", team_id="team1")
        assert ns.team_id == "team1"

    def test_to_string_without_team(self):
        ns = Namespace(tenant_id="t", workspace_id="ws", agent_name="a")
        assert ns.to_string() == "t/ws/a"

    def test_to_string_with_team(self):
        ns = Namespace(tenant_id="t", workspace_id="ws", agent_name="a", team_id="team")
        assert ns.to_string() == "t/ws/team/a"

    def test_from_string_3_parts(self):
        ns = Namespace.from_string("t/ws/a")
        assert ns.tenant_id == "t"
        assert ns.workspace_id == "ws"
        assert ns.agent_name == "a"
        assert ns.team_id is None

    def test_from_string_4_parts(self):
        ns = Namespace.from_string("t/ws/team/a")
        assert ns.tenant_id == "t"
        assert ns.workspace_id == "ws"
        assert ns.agent_name == "a"
        assert ns.team_id == "team"

    def test_from_string_invalid(self):
        with pytest.raises(ValueError, match="Invalid namespace"):
            Namespace.from_string("only-two")

    def test_empty_tenant_rejected(self):
        with pytest.raises(ValueError):
            Namespace(tenant_id="", workspace_id="ws", agent_name="a")

    def test_empty_workspace_rejected(self):
        with pytest.raises(ValueError):
            Namespace(tenant_id="t", workspace_id="", agent_name="a")

    def test_empty_agent_rejected(self):
        with pytest.raises(ValueError):
            Namespace(tenant_id="t", workspace_id="ws", agent_name="")

    def test_special_chars_rejected(self):
        with pytest.raises(ValueError):
            Namespace(tenant_id="t!", workspace_id="ws", agent_name="a")

    def test_valid_chars(self):
        ns = Namespace(tenant_id="my-tenant_1", workspace_id="ws.test", agent_name="a1")
        assert ns.to_string() == "my-tenant_1/ws.test/a1"

    def test_frozen(self):
        ns = Namespace(tenant_id="t", workspace_id="ws", agent_name="a")
        with pytest.raises(AttributeError):
            ns.tenant_id = "other"


# ============================================================
# Query
# ============================================================

class TestQuery:
    def test_from_text_english_question(self):
        q = Query.from_text("What is the weather?")
        assert q.raw_text == "What is the weather?"
        assert q.normalized_text == "What is the weather?"
        assert q.language == "en"
        assert q.query_type == "question"

    def test_from_text_english_statement(self):
        q = Query.from_text("The sky is blue")
        assert q.query_type == "statement"

    def test_from_text_chinese(self):
        q = Query.from_text("今天天气怎么样")
        assert q.language == "zh"

    def test_from_text_normalizes_whitespace(self):
        q = Query.from_text("  hello   world  ")
        assert q.normalized_text == "hello world"
        assert q.raw_text == "  hello   world  "

    def test_from_text_question_start_words(self):
        for text in ["how do I", "where is it", "who are you", "when is it"]:
            q = Query.from_text(text)
            assert q.query_type == "question", f"Expected question for: {text}"

    def test_to_dict_from_dict(self):
        q = Query.from_text("Test query?")
        d = q.to_dict()
        q2 = Query.from_dict(d)
        assert q2.raw_text == q.raw_text
        assert q2.normalized_text == q.normalized_text
        assert q2.language == q.language
        assert q2.query_type == q.query_type

    def test_frozen(self):
        q = Query.from_text("test")
        with pytest.raises(AttributeError):
            q.raw_text = "other"


# ============================================================
# TimeWindow
# ============================================================

class TestTimeWindow:
    def test_valid_construction(self):
        start = datetime(2026, 1, 1, 0, 0, 0)
        end = datetime(2026, 1, 2, 0, 0, 0)
        tw = TimeWindow(start=start, end=end)
        assert tw.start == start
        assert tw.end == end

    def test_end_before_start_rejected(self):
        start = datetime(2026, 1, 2, 0, 0, 0)
        end = datetime(2026, 1, 1, 0, 0, 0)
        with pytest.raises(ValueError, match="after or equal to start"):
            TimeWindow(start=start, end=end)

    def test_equal_start_end(self):
        t = datetime(2026, 1, 1, 0, 0, 0)
        tw = TimeWindow(start=t, end=t)
        assert tw.duration_seconds == 0.0

    def test_duration_seconds(self):
        start = datetime(2026, 1, 1, 0, 0, 0)
        end = datetime(2026, 1, 1, 2, 30, 0)
        tw = TimeWindow(start=start, end=end)
        assert tw.duration_seconds == 9000.0

    def test_contains(self):
        start = datetime(2026, 1, 1)
        end = datetime(2026, 1, 3)
        tw = TimeWindow(start=start, end=end)
        assert tw.contains(datetime(2026, 1, 2)) is True
        assert tw.contains(datetime(2026, 1, 1)) is True  # inclusive
        assert tw.contains(datetime(2025, 12, 31)) is False

    def test_overlaps_true(self):
        tw1 = TimeWindow(start=datetime(2026, 1, 1), end=datetime(2026, 1, 5))
        tw2 = TimeWindow(start=datetime(2026, 1, 3), end=datetime(2026, 1, 7))
        assert tw1.overlaps(tw2) is True

    def test_overlaps_false(self):
        tw1 = TimeWindow(start=datetime(2026, 1, 1), end=datetime(2026, 1, 3))
        tw2 = TimeWindow(start=datetime(2026, 1, 4), end=datetime(2026, 1, 7))
        assert tw1.overlaps(tw2) is False

    def test_frozen(self):
        tw = TimeWindow(start=datetime(2026, 1, 1), end=datetime(2026, 1, 2))
        with pytest.raises(AttributeError):
            tw.start = datetime(2026, 2, 1)


# ============================================================
# TTL
# ============================================================

class TestTTL:
    def test_valid_construction(self):
        ttl = TTL(seconds=3600)
        assert ttl.seconds == 3600

    def test_zero_allowed(self):
        ttl = TTL(seconds=0)
        assert ttl.seconds == 0

    def test_negative_rejected(self):
        with pytest.raises(ValueError, match="non-negative"):
            TTL(seconds=-1)

    def test_human_readable_days(self):
        assert str(TTL(seconds=172800)) == "2d"

    def test_human_readable_hours(self):
        assert str(TTL(seconds=7200)) == "2h"

    def test_human_readable_minutes(self):
        assert str(TTL(seconds=300)) == "5m"

    def test_human_readable_seconds(self):
        assert str(TTL(seconds=45)) == "45s"

    def test_to_dict_from_dict(self):
        ttl = TTL(seconds=1800)
        d = ttl.to_dict()
        assert d == {"seconds": 1800}
        assert TTL.from_dict(d) == ttl

    def test_frozen(self):
        ttl = TTL(seconds=60)
        with pytest.raises(AttributeError):
            ttl.seconds = 120


# ============================================================
# RecallTimeWindow
# ============================================================

class TestRecallTimeWindow:
    def test_default_window(self):
        rtw = RecallTimeWindow.default_window()
        assert rtw.end >= rtw.start
        assert rtw.duration_seconds <= 24 * 3600 + 1  # ~24h
