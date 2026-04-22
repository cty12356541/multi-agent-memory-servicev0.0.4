"""
Unit tests for nlp.query_processor — QueryProcessor.process() method.

Tests:
- Entity extraction from Chinese queries
- Action extraction
- Time range identification
- Query rewrite/expansion
- Filter building
- Intent classification
"""

import pytest

from nlp.query_processor import QueryProcessor, process_query


# ---------------------------------------------------------------------------
# Shared processor (loads HanLP model once)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def processor():
    return QueryProcessor()


# ==================== process() basic ====================

class TestProcessBasic:

    def test_returns_expected_keys(self, processor):
        result = processor.process("张三是谁")
        assert "original" in result
        assert "entities" in result
        assert "actions" in result
        assert "time_range" in result
        assert "rewritten" in result
        assert "filters" in result
        assert "intent" in result

    def test_empty_query(self, processor):
        result = processor.process("")
        assert result["original"] == ""
        assert result["entities"] == []
        assert result["actions"] == []
        assert result["time_range"] is None

    def test_none_query(self, processor):
        result = processor.process(None)
        assert result["entities"] == []


# ==================== Entity extraction ====================

class TestEntityExtraction:

    def test_extracts_person_entity(self, processor):
        result = processor.process("张三在北京工作")
        assert len(result["entities"]) >= 1
        # At least one entity should be found (张三 and/or 北京)

    def test_extracts_location_entity(self, processor):
        result = processor.process("上海今天天气怎么样")
        assert isinstance(result["entities"], list)


# ==================== Action extraction ====================

class TestActionExtraction:

    def test_extracts_verbs(self, processor):
        result = processor.process("查看服务器的状态")
        assert isinstance(result["actions"], list)
        # "查看" should be detected as a verb with real POS tags
        assert len(result["actions"]) > 0, "No verbs extracted — POS tagging may still be broken"
        assert "查看" in result["actions"], f"Expected '查看' in actions, got: {result['actions']}"

    def test_multiple_verbs(self, processor):
        result = processor.process("张三修理了设备并测试了系统")
        assert isinstance(result["actions"], list)
        assert len(result["actions"]) >= 1


# ==================== Time range ====================

class TestTimeRange:

    def test_today(self, processor):
        result = processor.process("今天的任务是什么？")
        tr = result["time_range"]
        assert tr is not None
        assert tr["type"] == "days"
        assert tr["value"] == 0

    def test_yesterday(self, processor):
        result = processor.process("昨天做了什么")
        tr = result["time_range"]
        assert tr is not None
        assert tr["type"] == "days"
        assert tr["value"] == -1

    def test_last_week(self, processor):
        result = processor.process("上周有什么重要事件")
        tr = result["time_range"]
        assert tr is not None
        assert tr["type"] == "weeks"
        assert tr["value"] == -1

    def test_recent_n_days(self, processor):
        result = processor.process("最近3天有什么变化")
        tr = result["time_range"]
        assert tr is not None
        assert tr["type"] == "range"
        assert "start" in tr
        assert "end" in tr

    def test_no_time_keyword(self, processor):
        result = processor.process("张三的工作内容")
        assert result["time_range"] is None

    def test_year_pattern(self, processor):
        result = processor.process("2024年发生了什么")
        tr = result["time_range"]
        assert tr is not None
        assert tr.get("type") == "date" or tr.get("match") is not None


# ==================== Query rewrite ====================

class TestQueryRewrite:

    def test_rewrite_expands(self, processor):
        result = processor.process("修复网络问题")
        rewritten = result["rewritten"]
        assert isinstance(rewritten, str)
        assert len(rewritten) > 0

    def test_rewrite_contains_synonyms(self, processor):
        result = processor.process("修复网络问题")
        rewritten = result["rewritten"]
        # Should contain original or expansions
        assert "修复" in rewritten or "解决" in rewritten or "网络" in rewritten


# ==================== Filter building ====================

class TestFilterBuilding:

    def test_filters_contain_entities(self, processor):
        result = processor.process("张三在北京工作")
        filters = result["filters"]
        assert "entities" in filters
        assert isinstance(filters["entities"], list)

    def test_filters_contain_time(self, processor):
        result = processor.process("昨天张三做了什么")
        filters = result["filters"]
        assert "time" in filters

    def test_filters_contain_relation_type(self, processor):
        result = processor.process("查看服务器状态")
        filters = result["filters"]
        assert "relation_type" in filters


# ==================== Intent classification ====================

class TestIntentClassification:

    def test_list_query_intent(self, processor):
        result = processor.process("有哪些服务器需要维护？")
        assert result["intent"]["intent"] == "list_query"

    def test_time_query_intent(self, processor):
        result = processor.process("最近发生了什么事")
        assert result["intent"]["intent"] == "time_query"

    def test_fact_query_default(self, processor):
        result = processor.process("张三")
        assert result["intent"]["intent"] == "fact_query"


# ==================== process_query convenience function ====================

class TestProcessQueryFunction:

    def test_convenience_function(self):
        result = process_query("测试查询")
        assert isinstance(result, dict)
        assert "original" in result
