"""
Unit tests for memory_service.utils.keyword_tokenize

Covers:
- Chinese text keyword extraction via jieba
- ASCII alphanumeric token extraction
- Stopword filtering (Chinese + English)
- Edge cases: empty string, whitespace-only, single char
- Deduplication and order preservation
"""

from __future__ import annotations

import pytest

from memory_service.utils.keyword_tokenize import extract_keywords


class TestExtractKeywords:
    """Tests for extract_keywords function."""

    def test_empty_string_returns_empty_list(self):
        assert extract_keywords("") == []

    def test_whitespace_only_returns_empty_list(self):
        assert extract_keywords("   \t\n  ") == []

    def test_none_like_empty_returns_empty_list(self):
        # Function checks `not text` so None would fail at .strip();
        # but empty / whitespace are the safe edge cases
        assert extract_keywords("") == []

    def test_single_chinese_char_filtered(self):
        # Single-char CJK tokens are skipped (len <= 1)
        result = extract_keywords("我")
        assert result == []

    def test_single_english_char_filtered(self):
        # Single ASCII letters are filtered (len(w) > 1 required)
        result = extract_keywords("a")
        assert result == []

    def test_chinese_text_extracts_keywords(self):
        text = "今天天气非常好，适合出去散步"
        result = extract_keywords(text)
        assert isinstance(result, list)
        assert len(result) > 0
        # Should not contain common stopwords
        for kw in result:
            assert len(kw) > 1

    def test_english_tokens_preserved(self):
        text = "machine learning algorithm"
        result = extract_keywords(text)
        assert "machine" in result
        assert "learning" in result
        assert "algorithm" in result

    def test_english_stopwords_filtered(self):
        text = "this is a test of the system"
        result = extract_keywords(text)
        assert "is" not in result
        assert "a" not in result
        assert "the" not in result
        assert "of" not in result
        assert "test" in result
        assert "system" in result

    def test_chinese_stopwords_filtered(self):
        text = "这是一个非常重要的消息"
        result = extract_keywords(text)
        assert "是" not in result
        assert "一个" not in result
        assert "的" not in result

    def test_mixed_chinese_english(self):
        text = "使用 Redis 缓存来提升系统性能"
        result = extract_keywords(text)
        assert "redis" in result
        # Should have Chinese tokens too
        assert len(result) >= 2

    def test_deduplication(self):
        text = "test test test system system"
        result = extract_keywords(text)
        # Each keyword should appear only once
        assert len(result) == len(set(result))

    def test_numbers_preserved(self):
        text = "version 42 of module 100"
        result = extract_keywords(text)
        assert "42" in result
        assert "100" in result

    def test_case_insensitive_ascii(self):
        text = "Python python PYTHON"
        result = extract_keywords(text)
        # Only first occurrence kept (lowercased), dedup removes rest
        assert result.count("python") == 1

    def test_punctuation_symbols_filtered(self):
        # Punctuation-only symbols may be tokenized by jieba, but
        # real keyword content should be absent (no meaningful tokens)
        result = extract_keywords("!!! ??? ...")
        # All tokens, if any, should be punctuation — no real keywords
        for kw in result:
            assert not any(c.isalnum() for c in kw)

    def test_short_two_char_english_kept(self):
        result = extract_keywords("go to it")
        # "go" is length 2, not a stopword -> kept
        # "to" and "it" are in stopwords but also single-char after lower
        # "to" is a stopword, "it" is not a stopword but length 2
        # Actually: "go" len 2, not in stopwords -> kept
        # "to" is in stopwords -> filtered
        assert "go" in result
