"""
Unit tests for nlp.semantic_chunker — SemanticChunker.chunk() method.

Tests:
- Paragraph boundary (double newline)
- Sentence boundary (。！？)
- Chunk size / min / max boundaries
- Edge cases: empty string, single sentence, very long text
- chunk_to_texts convenience method
"""

import pytest

from nlp.semantic_chunker import SemanticChunker


# ==================== Basic chunking ====================

class TestBasicChunking:

    def test_empty_string(self):
        ch = SemanticChunker()
        result = ch.chunk("")
        assert isinstance(result, list)
        assert len(result) == 1
        assert result[0]["text"] == ""

    def test_empty_returns_start_zero(self):
        ch = SemanticChunker()
        result = ch.chunk("")
        assert result[0]["start"] == 0

    def test_short_text_returns_single_chunk(self):
        ch = SemanticChunker(chunk_size=500, min_chunk_size=100)
        text = "这是一段很短的文本。"
        result = ch.chunk(text)
        assert len(result) == 1
        assert result[0]["text"] == text
        assert result[0]["start"] == 0
        assert result[0]["end"] == len(text)

    def test_chunk_dict_structure(self):
        ch = SemanticChunker()
        text = "这是一段测试文本。"
        result = ch.chunk(text)
        for chunk in result:
            assert "text" in chunk
            assert "start" in chunk
            assert "end" in chunk
            assert "score" in chunk

    def test_text_below_min_chunk_size_returns_single(self):
        ch = SemanticChunker(chunk_size=500, min_chunk_size=100)
        text = "很短"
        result = ch.chunk(text)
        assert len(result) == 1
        assert result[0]["text"] == "很短"


# ==================== Paragraph boundary ====================

class TestParagraphBoundary:

    def test_paragraph_split_with_many_sentences(self):
        """Use overlap=0 to avoid infinite loop with single paragraph boundary."""
        ch = SemanticChunker(chunk_size=30, min_chunk_size=5, max_chunk_size=500, chunk_overlap=0)
        para1 = "第一个段落开始写。继续第一段。再来几句。"
        para2 = "第二个段落开始。继续第二段。再来几句。"
        text = para1 + "\n\n" + para2
        result = ch.chunk(text)
        assert len(result) >= 2
        full = " ".join(c["text"] for c in result)
        assert "第一个段落" in full

    def test_paragraph_boundary_detected_in_boundaries(self):
        """Verify _find_boundaries picks up paragraph breaks."""
        ch = SemanticChunker()
        text = "段落一。\n\n段落二。"
        boundaries = ch._find_boundaries(text)
        types = [btype for _, _, btype in boundaries]
        assert "paragraph" in types


# ==================== Sentence boundary ====================

class TestSentenceBoundary:

    def test_sentence_end_marks(self):
        ch = SemanticChunker(chunk_size=20, min_chunk_size=5, max_chunk_size=200, chunk_overlap=0)
        text = "第一句结束。第二句结束！第三句结束？"
        result = ch.chunk(text)
        assert len(result) >= 1
        full = "".join(c["text"].replace(" ", "") for c in result)
        assert "第一句" in full

    def test_exclamation_mark_boundary(self):
        ch = SemanticChunker(chunk_size=15, min_chunk_size=3, max_chunk_size=200, chunk_overlap=0)
        text = "重要通知！请立即处理！时间紧迫！"
        result = ch.chunk(text)
        assert len(result) >= 2

    def test_question_mark_boundary(self):
        ch = SemanticChunker(chunk_size=10, min_chunk_size=3, max_chunk_size=200, chunk_overlap=0)
        text = "你去哪里？我也要去！一起走吧。"
        result = ch.chunk(text)
        assert len(result) >= 2

    def test_boundary_types_in_find_boundaries(self):
        ch = SemanticChunker()
        text = "句子一。句子二！句子三？逗号，分号；"
        boundaries = ch._find_boundaries(text)
        btypes = {btype for _, _, btype in boundaries}
        assert "sentence" in btypes


# ==================== Chunk size boundaries ====================

class TestChunkSizeBoundaries:

    def test_small_chunk_size_produces_more_chunks(self):
        ch_small = SemanticChunker(chunk_size=15, min_chunk_size=3, max_chunk_size=200, chunk_overlap=0)
        ch_large = SemanticChunker(chunk_size=500, min_chunk_size=5, max_chunk_size=1000)
        text = "这是一个测试句子。用于验证分块功能。不同大小的文本应该产生不同数量的分块结果。"
        r_small = ch_small.chunk(text)
        r_large = ch_large.chunk(text)
        assert len(r_small) >= len(r_large)

    def test_text_shorter_than_chunk_size(self):
        ch = SemanticChunker(chunk_size=1000, min_chunk_size=5)
        text = "短文本。"
        result = ch.chunk(text)
        assert len(result) == 1
        assert result[0]["text"] == text


# ==================== Overlap ====================

class TestChunkOverlap:

    def test_overlap_default_value(self):
        """Verify default overlap is 50."""
        ch = SemanticChunker()
        assert ch.chunk_overlap == 50

    def test_zero_overlap_splits_cleanly(self):
        ch = SemanticChunker(chunk_size=15, min_chunk_size=3, max_chunk_size=200, chunk_overlap=0)
        text = "第一部分内容。第二部分内容。第三部分内容。"
        result = ch.chunk(text)
        assert len(result) >= 2
        # With no overlap, start of next == end of previous
        for i in range(len(result) - 1):
            assert result[i + 1]["start"] == result[i]["end"]

    def test_custom_overlap_set(self):
        ch = SemanticChunker(chunk_overlap=10)
        assert ch.chunk_overlap == 10


# ==================== chunk_to_texts convenience ====================

class TestChunkToTexts:

    def test_returns_strings(self):
        ch = SemanticChunker()
        text = "这是一个简单的测试文本。"
        texts = ch.chunk_to_texts(text)
        assert isinstance(texts, list)
        assert all(isinstance(t, str) for t in texts)
        assert len(texts) >= 1

    def test_empty_input(self):
        ch = SemanticChunker()
        texts = ch.chunk_to_texts("")
        assert texts == [""]


# ==================== Merge small chunks ====================

class TestMergeSmallChunks:

    def test_tiny_chunks_merged(self):
        ch = SemanticChunker(chunk_size=20, min_chunk_size=15, max_chunk_size=200, chunk_overlap=0)
        text = "短。比较长的内容在这里继续写下去。"
        result = ch.chunk(text)
        # After merge, should have reasonable results
        for chunk in result:
            assert len(chunk["text"]) > 0


# ==================== _find_boundaries internal ====================

class TestFindBoundaries:

    def test_finds_paragraph_boundaries(self):
        ch = SemanticChunker()
        text = "para1\n\npara2\n\npara3"
        bounds = ch._find_boundaries(text)
        para_bounds = [(p, s, t) for p, s, t in bounds if t == "paragraph"]
        assert len(para_bounds) == 2

    def test_finds_sentence_boundaries(self):
        ch = SemanticChunker()
        text = "句子一。句子二！句子三？"
        bounds = ch._find_boundaries(text)
        sent_bounds = [(p, s, t) for p, s, t in bounds if t == "sentence"]
        assert len(sent_bounds) == 3

    def test_finds_subsentence_boundaries(self):
        ch = SemanticChunker()
        text = "部分一，部分二；部分三，部分四；"
        bounds = ch._find_boundaries(text)
        sub_bounds = [(p, s, t) for p, s, t in bounds if t == "subsentence"]
        assert len(sub_bounds) >= 2

    def test_no_boundaries_in_plain_text(self):
        ch = SemanticChunker()
        text = "没有标点的纯文本内容"
        bounds = ch._find_boundaries(text)
        assert len(bounds) == 0

    def test_boundaries_sorted_by_position(self):
        ch = SemanticChunker()
        text = "第一句。第二句！\n\n段落。"
        bounds = ch._find_boundaries(text)
        positions = [p for p, _, _ in bounds]
        assert positions == sorted(positions)


# ==================== Mixed boundaries ====================

class TestMixedBoundaries:

    def test_paragraph_and_sentence_mixed(self):
        ch = SemanticChunker(chunk_size=30, min_chunk_size=5, max_chunk_size=500, chunk_overlap=0)
        text = (
            "第一个段落的第一句话。第一段的第二句话。\n\n"
            "第二个段落的第一句话。第二段的第二句话。"
        )
        result = ch.chunk(text)
        assert len(result) >= 1
        full = "".join(c["text"].replace(" ", "") for c in result)
        assert "第一个段落" in full
        assert "第二个段落" in full
