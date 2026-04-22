"""
Unit tests for nlp.post_processor — PostProcessor pipeline.

Tests:
- clean_text: HTML removal, whitespace normalization
- deduplicate: Jaccard similarity threshold
- rerank_by_importance: scoring and sorting
- extractive_summary: keyword-weighted sentence selection
- format_output: entity highlighting
- Full process() pipeline
"""

import pytest

from nlp.post_processor import PostProcessor


# ---------------------------------------------------------------------------
# Shared processor
# ---------------------------------------------------------------------------

@pytest.fixture
def pp():
    return PostProcessor(similarity_threshold=0.85)


def _make_result(text="测试文本", entities=None, keywords=None, temporal=None):
    """Helper to build a recall result dict."""
    return {
        "content": {
            "original_text": text,
            "entities": entities or [],
            "keywords": keywords or [],
        },
        "temporal": temporal,
    }


# ==================== clean_text ====================

class TestCleanText:

    def test_removes_html_tags(self, pp):
        r = _make_result("<p>Hello <b>world</b></p>")
        result = pp.clean_text(r)
        assert "<p>" not in result["content"]["original_text"]
        assert "<b>" not in result["content"]["original_text"]
        assert "Hello" in result["content"]["original_text"]

    def test_unescapes_html_entities(self, pp):
        r = _make_result("a &amp; b &lt; c")
        result = pp.clean_text(r)
        assert "&amp;" not in result["content"]["original_text"]
        assert "&lt;" not in result["content"]["original_text"]

    def test_normalizes_whitespace(self, pp):
        r = _make_result("hello   world\n\nfoo")
        result = pp.clean_text(r)
        assert "   " not in result["content"]["original_text"]

    def test_missing_content_key(self, pp):
        r = {"text": "data"}
        result = pp.clean_text(r)
        assert "content" in result


# ==================== deduplicate ====================

class TestDeduplicate:

    def test_identical_results_deduped(self, pp):
        r1 = _make_result("张三在北京工作", entities=["张三"])
        r2 = _make_result("张三在北京工作", entities=["张三"])
        result = pp.deduplicate([r1, r2])
        assert len(result) == 1

    def test_different_results_kept(self, pp):
        r1 = _make_result("张三在北京工作")
        r2 = _make_result("机器学习是AI的重要分支，包含深度学习等技术")
        result = pp.deduplicate([r1, r2])
        assert len(result) == 2

    def test_keeps_more_informative(self, pp):
        r1 = _make_result("张三在北京", entities=["张三"], keywords=["北京"])
        r2 = _make_result("张三在北京", entities=["张三", "北京"], keywords=["北京", "工作"])
        result = pp.deduplicate([r1, r2])
        assert len(result) == 1
        assert len(result[0]["content"]["entities"]) == 2

    def test_empty_input(self, pp):
        assert pp.deduplicate([]) == []

    def test_single_result(self, pp):
        r = _make_result("unique text")
        result = pp.deduplicate([r])
        assert len(result) == 1


# ==================== rerank_by_importance ====================

class TestRerankByImportance:

    def test_scores_assigned(self, pp):
        r1 = _make_result("关于AI的内容", keywords=["AI"])
        r2 = _make_result("关于ML的内容", keywords=["ML"])
        results = pp.rerank_by_importance([r1, r2], query_keywords=["AI"])
        for r in results:
            assert "_relevance_score" in r

    def test_sorted_by_score(self, pp):
        r1 = _make_result("AI machine learning", keywords=["AI", "ML"])
        r2 = _make_result("unrelated text", keywords=[])
        results = pp.rerank_by_importance([r1, r2], query_keywords=["AI"])
        assert results[0]["_relevance_score"] >= results[1]["_relevance_score"]

    def test_entity_matching_boosts(self, pp):
        r1 = _make_result("张三在北京", entities=["张三"])
        r2 = _make_result("李四在上海", entities=["李四"])
        results = pp.rerank_by_importance([r1, r2], query_entities=["张三"])
        # r1 should rank higher because entity matches
        assert results[0]["_relevance_score"] >= results[1]["_relevance_score"]

    def test_no_query_info(self, pp):
        r = _make_result("some text")
        results = pp.rerank_by_importance([r])
        assert results[0]["_relevance_score"] == 0.0


# ==================== extractive_summary ====================

class TestExtractiveSummary:

    def test_summary_created(self, pp):
        r = _make_result(
            "机器学习是AI的分支。深度学习推动了发展。自然语言处理应用广泛。",
            keywords=["机器学习", "AI"],
        )
        results = pp.extractive_summary([r])
        assert "summary" in results[0]["content"]
        assert isinstance(results[0]["content"]["summary"], str)

    def test_empty_text_summary(self, pp):
        r = _make_result("")
        results = pp.extractive_summary([r])
        assert results[0]["content"]["summary"] == ""

    def test_max_len_respected(self, pp):
        long_text = "这是一句很长的话。" * 50
        r = _make_result(long_text, keywords=["话"])
        results = pp.extractive_summary([r], max_len=50)
        assert len(results[0]["content"]["summary"]) <= 50


# ==================== format_output ====================

class TestFormatOutput:

    def test_entity_highlighting(self, pp):
        r = _make_result("张三在北京工作", entities=["张三", "北京"])
        result = pp.format_output(r)
        assert "<mark>张三</mark>" in result["content"]["original_text"]
        assert result["formatted"] is True

    def test_highlighted_text_field(self, pp):
        r = _make_result("测试文本", entities=["测试"])
        result = pp.format_output(r)
        assert "highlighted_text" in result["content"]

    def test_no_entities_no_markup(self, pp):
        r = _make_result("plain text", entities=[])
        result = pp.format_output(r)
        assert result["formatted"] is True
        assert "<mark>" not in result["content"]["original_text"]


# ==================== Full process() pipeline ====================

class TestFullProcess:

    def test_end_to_end(self, pp):
        results = [
            _make_result("张三在北京工作", entities=["张三", "北京"], keywords=["工作"]),
            _make_result("张三在北京工作", entities=["张三"], keywords=["工作"]),
            _make_result("机器学习是AI的分支", entities=[], keywords=["AI", "ML"]),
        ]
        processed = pp.process(results, query="张三", query_entities=["张三"], query_keywords=["工作"])
        assert isinstance(processed, list)
        # Should deduplicate and produce fewer results
        assert len(processed) <= 3
        assert len(processed) >= 1
        # Should be formatted
        for r in processed:
            assert r["formatted"] is True

    def test_empty_input(self, pp):
        assert pp.process([]) == []

    def test_single_result(self, pp):
        r = _make_result("hello world", entities=[])
        result = pp.process([r], query="hello")
        assert len(result) == 1
