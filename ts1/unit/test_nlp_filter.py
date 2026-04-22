"""
Unit tests for nlp.multi_filter — MultiFilter class and create_filter() function.

Tests:
- add_entity_filter, add_entity_exact_filter
- add_time_filter
- add_relation_filter, add_keyword_filter
- create_filter convenience function
- build, clear, chaining
"""

import pytest

from nlp.multi_filter import MultiFilter, create_filter


# ==================== MultiFilter class ====================

class TestMultiFilterInit:

    def test_empty_init(self):
        f = MultiFilter()
        assert f.filters == {}
        assert f.build() == {}


class TestAddEntityFilter:

    def test_add_entities(self):
        f = MultiFilter()
        f.add_entity_filter(["张三", "李四"])
        result = f.build()
        assert "entities" in result
        assert result["entities"]["$in"] == ["张三", "李四"]

    def test_empty_list_skipped(self):
        f = MultiFilter()
        f.add_entity_filter([])
        assert "entities" not in f.filters

    def test_none_list_skipped(self):
        f = MultiFilter()
        f.add_entity_filter(None)
        assert "entities" not in f.filters


class TestAddEntityExactFilter:

    def test_exact_entity(self):
        f = MultiFilter()
        f.add_entity_exact_filter("张三")
        result = f.build()
        assert result["entities"] == "张三"


class TestAddTimeFilter:

    def test_days_filter(self):
        f = MultiFilter()
        f.add_time_filter("days", -1)
        result = f.build()
        assert result["time_range"]["type"] == "days"
        assert result["time_range"]["value"] == -1

    def test_weeks_filter(self):
        f = MultiFilter()
        f.add_time_filter("weeks", -2)
        result = f.build()
        assert result["time_range"]["type"] == "weeks"
        assert result["time_range"]["value"] == -2


class TestAddRelationFilter:

    def test_add_relations(self):
        f = MultiFilter()
        f.add_relation_filter(["agent", "patient"])
        result = f.build()
        assert "relation_types" in result
        assert result["relation_types"]["$in"] == ["agent", "patient"]

    def test_empty_list_skipped(self):
        f = MultiFilter()
        f.add_relation_filter([])
        assert "relation_types" not in f.filters


class TestAddKeywordFilter:

    def test_add_keywords(self):
        f = MultiFilter()
        f.add_keyword_filter(["AI", "ML"])
        result = f.build()
        assert "keywords" in result
        assert result["keywords"]["$in"] == ["AI", "ML"]

    def test_empty_list_skipped(self):
        f = MultiFilter()
        f.add_keyword_filter([])
        assert "keywords" not in f.filters


class TestChaining:

    def test_chain_multiple_filters(self):
        result = (
            MultiFilter()
            .add_entity_filter(["张三"])
            .add_time_filter("days", -1)
            .add_keyword_filter(["AI"])
            .add_relation_filter(["agent"])
            .build()
        )
        assert "entities" in result
        assert "time_range" in result
        assert "keywords" in result
        assert "relation_types" in result

    def test_clear_resets(self):
        f = MultiFilter()
        f.add_entity_filter(["a"])
        f.add_time_filter("days", 0)
        f.clear()
        assert f.build() == {}

    def test_clear_chainable(self):
        f = MultiFilter().add_entity_filter(["a"]).clear().add_keyword_filter(["b"])
        result = f.build()
        assert "entities" not in result
        assert "keywords" in result


# ==================== create_filter convenience ====================

class TestCreateFilter:

    def test_no_args_returns_empty(self):
        result = create_filter()
        assert result == {}

    def test_with_entities(self):
        result = create_filter(entities=["张三"])
        assert result["entities"]["$in"] == ["张三"]

    def test_with_time_range(self):
        result = create_filter(time_range={"type": "days", "value": -1})
        assert result["time_range"]["type"] == "days"
        assert result["time_range"]["value"] == -1

    def test_with_keywords(self):
        result = create_filter(keywords=["AI", "ML"])
        assert result["keywords"]["$in"] == ["AI", "ML"]

    def test_all_params(self):
        result = create_filter(
            entities=["e1"],
            time_range={"type": "weeks", "value": -1},
            keywords=["k1"],
        )
        assert len(result) == 3

    def test_time_range_missing_keys_defaults(self):
        result = create_filter(time_range={"type": "months", "value": -3})
        assert result["time_range"]["type"] == "months"
        assert result["time_range"]["value"] == -3

    def test_time_range_empty_dict_skipped(self):
        result = create_filter(time_range={})
        assert "time_range" not in result
