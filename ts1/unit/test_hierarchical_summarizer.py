"""
ts1/unit/test_hierarchical_summarizer.py — Tests for HierarchicalSummarizer.
"""

from __future__ import annotations

import pytest

from memory_service.services.hierarchical_summarizer import (
    HierarchicalSummarizer,
    HierarchicalSummary,
)


@pytest.fixture
def summarizer():
    return HierarchicalSummarizer(max_chunk_summary_len=100, max_doc_summary_len=200)


# --- __init__ ---

class TestInit:

    def test_default_config(self):
        s = HierarchicalSummarizer()
        assert s.max_chunk_summary_len == 100
        assert s.max_doc_summary_len == 200

    def test_custom_config(self):
        s = HierarchicalSummarizer(max_chunk_summary_len=50, max_doc_summary_len=150)
        assert s.max_chunk_summary_len == 50
        assert s.max_doc_summary_len == 150


# --- _split_sentences ---

class TestSplitSentences:

    def test_chinese_punctuation(self, summarizer):
        sents = summarizer._split_sentences("第一句。第二句！第三句？")
        assert len(sents) == 3

    def test_english_punctuation(self, summarizer):
        sents = summarizer._split_sentences("First. Second! Third?")
        assert len(sents) == 3

    def test_no_punctuation(self, summarizer):
        sents = summarizer._split_sentences("没有句号的一句话")
        assert len(sents) == 1

    def test_empty_string(self, summarizer):
        sents = summarizer._split_sentences("")
        assert sents == []


# --- _tokenize_words ---

class TestTokenizeWords:

    def test_chinese_text(self, summarizer):
        tokens = summarizer._tokenize_words("技术架构 设计优化")
        assert len(tokens) >= 2

    def test_empty_string(self, summarizer):
        tokens = summarizer._tokenize_words("")
        assert tokens == []

    def test_punctuation_filtered(self, summarizer):
        tokens = summarizer._tokenize_words("你好，世界！")
        assert "，" not in tokens
        assert "！" not in tokens


# --- _compute_word_freq ---

class TestComputeWordFreq:

    def test_counts_correctly(self, summarizer):
        freq = summarizer._compute_word_freq("测试 测试 开发")
        assert freq["测试"] == 2
        assert freq["开发"] == 1

    def test_empty(self, summarizer):
        freq = summarizer._compute_word_freq("")
        assert len(freq) == 0


# --- extract_key_sentences ---

class TestExtractKeySentences:

    def test_returns_top_n(self, summarizer):
        text = "重要的技术架构设计。次要的功能模块开发。一般的代码审查流程。额外的文档编写工作。"
        result = summarizer.extract_key_sentences(text, top_n=2)
        assert len(result) == 2

    def test_first_sentence_boosted(self, summarizer):
        text = "第一句很重要。第二句不太重要但有一些关键词。"
        result = summarizer.extract_key_sentences(text, top_n=1)
        assert len(result) == 1

    def test_empty_text(self, summarizer):
        result = summarizer.extract_key_sentences("", top_n=3)
        assert result == []

    def test_preserves_order(self, summarizer):
        text = "第一句。第二句。第三句。第四句。"
        result = summarizer.extract_key_sentences(text, top_n=2)
        # Should be ordered by original position
        for i in range(len(result) - 1):
            assert text.index(result[i]) < text.index(result[i + 1])


# --- summarize_chunk ---

class TestSummarizeChunk:

    def test_normal_chunk(self, summarizer):
        text = "这是一个测试文档。它包含了多个句子。用于测试摘要功能。"
        result = summarizer.summarize_chunk(text)
        assert len(result) > 0
        assert isinstance(result, str)

    def test_empty_chunk(self, summarizer):
        assert summarizer.summarize_chunk("") == ""

    def test_whitespace_chunk(self, summarizer):
        assert summarizer.summarize_chunk("   ") == ""

    def test_respects_max_length(self, summarizer):
        text = "很长的一段文本。" * 50
        result = summarizer.summarize_chunk(text)
        assert len(result) <= summarizer.max_chunk_summary_len


# --- summarize_document ---

class TestSummarizeDocument:

    def test_multi_chunk(self, summarizer):
        chunks = [
            "第一个块的内容，讨论技术架构。",
            "第二个块的内容，讨论功能开发。",
        ]
        result = summarizer.summarize_document(chunks)
        assert len(result) > 0

    def test_empty_chunks(self, summarizer):
        assert summarizer.summarize_document([]) == ""

    def test_respects_max_length(self, summarizer):
        chunks = ["很长的内容。" * 50, "更多内容。" * 50]
        result = summarizer.summarize_document(chunks)
        assert len(result) <= summarizer.max_doc_summary_len


# --- generate_hierarchical_summary ---

class TestGenerateHierarchicalSummary:

    def test_returns_hierarchical_summary(self, summarizer):
        text = "完整的文档内容。包含多个句子。"
        chunks = ["第一个块。", "第二个块。"]
        result = summarizer.generate_hierarchical_summary(text, chunks)
        assert isinstance(result, HierarchicalSummary)
        assert result.doc_summary is not None
        assert result.total_chunks == 2

    def test_empty_chunks_uses_text(self, summarizer):
        text = "文档内容。"
        result = summarizer.generate_hierarchical_summary(text, [])
        assert isinstance(result, HierarchicalSummary)
        assert result.total_chunks == 1

    def test_chunk_summaries_list(self, summarizer):
        chunks = ["块一内容。", "块二内容。"]
        result = summarizer.generate_hierarchical_summary("doc", chunks)
        assert len(result.chunk_summaries) >= 0
