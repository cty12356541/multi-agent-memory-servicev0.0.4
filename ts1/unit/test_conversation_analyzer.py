"""
ts1/unit/test_conversation_analyzer.py — Tests for ConversationAnalyzer.
"""

from __future__ import annotations

import pytest

from memory_service.services.conversation_analyzer import (
    ConversationAnalyzer,
    ConversationTurn,
    ConversationContext,
)


@pytest.fixture
def analyzer():
    return ConversationAnalyzer()


# --- detect_conversation ---

class TestDetectConversation:

    def test_detect_multi_turn(self, analyzer):
        text = "用户：你好\n助手：你好！有什么可以帮您？"
        assert analyzer.detect_conversation(text) is True

    def test_detect_no_conversation(self, analyzer):
        assert analyzer.detect_conversation("这是一段普通文本") is False

    def test_detect_single_turn(self, analyzer):
        assert analyzer.detect_conversation("用户：你好") is False

    def test_detect_case_insensitive(self, analyzer):
        text = "User: hello\nAssistant: hi there"
        assert analyzer.detect_conversation(text) is True

    def test_detect_chinese_markers(self, analyzer):
        text = "Q: 问题\nA: 回答\nQ: 另一个问题\nA: 另一个回答"
        assert analyzer.detect_conversation(text) is True

    def test_detect_empty_string(self, analyzer):
        assert analyzer.detect_conversation("") is False


# --- parse_conversation ---

class TestParseConversation:

    def test_parse_multi_turn(self, analyzer):
        text = "用户：今天天气如何？\n助手：今天晴天。"
        turns = analyzer.parse_conversation(text)
        assert len(turns) == 2
        assert turns[0].role == "user"
        assert turns[1].role == "assistant"
        assert "天气" in turns[0].content

    def test_parse_no_markers(self, analyzer):
        turns = analyzer.parse_conversation("普通文本内容")
        assert len(turns) == 1
        assert turns[0].role == "user"
        assert turns[0].content == "普通文本内容"

    def test_parse_empty_string(self, analyzer):
        turns = analyzer.parse_conversation("")
        assert len(turns) == 1
        assert turns[0].content == ""

    def test_parse_turn_index(self, analyzer):
        text = "用户：你好\n助手：你好\n用户：谢谢"
        turns = analyzer.parse_conversation(text)
        assert turns[0].turn_index == 0
        assert turns[1].turn_index == 1
        assert turns[2].turn_index == 2

    def test_parse_preserves_content(self, analyzer):
        text = "用户：这是一个长内容，包含很多信息。\n助手：我理解了。"
        turns = analyzer.parse_conversation(text)
        assert "长内容" in turns[0].content


# --- analyze_context ---

class TestAnalyzeContext:

    def test_analyze_returns_context(self, analyzer):
        turns = [
            ConversationTurn(role="user", content="你好", turn_index=0),
            ConversationTurn(role="assistant", content="你好！", turn_index=1),
        ]
        ctx = analyzer.analyze_context(turns)
        assert isinstance(ctx, ConversationContext)
        assert ctx.turns == turns
        assert isinstance(ctx.topic_drift, list)
        assert isinstance(ctx.intent_evolution, str)
        assert isinstance(ctx.summary, str)

    def test_intent_greeting(self, analyzer):
        turns = [ConversationTurn(role="user", content="你好", turn_index=0)]
        ctx = analyzer.analyze_context(turns)
        assert "greeting" in ctx.intent_evolution

    def test_intent_inquiry(self, analyzer):
        turns = [ConversationTurn(role="user", content="这是什么？", turn_index=0)]
        ctx = analyzer.analyze_context(turns)
        assert "inquiry" in ctx.intent_evolution

    def test_intent_gratitude(self, analyzer):
        turns = [ConversationTurn(role="user", content="谢谢你的帮助", turn_index=0)]
        ctx = analyzer.analyze_context(turns)
        assert "gratitude" in ctx.intent_evolution

    def test_intent_request(self, analyzer):
        turns = [ConversationTurn(role="user", content="请帮我查一下", turn_index=0)]
        ctx = analyzer.analyze_context(turns)
        assert "request" in ctx.intent_evolution

    def test_intent_correction(self, analyzer):
        turns = [ConversationTurn(role="user", content="不对，不是这样的", turn_index=0)]
        ctx = analyzer.analyze_context(turns)
        assert "correction" in ctx.intent_evolution

    def test_topic_drift_detection(self, analyzer):
        turns = [
            ConversationTurn(role="user", content="今天讨论技术架构", turn_index=0),
            ConversationTurn(role="user", content="明天天气怎么样？", turn_index=1),
        ]
        ctx = analyzer.analyze_context(turns)
        assert len(ctx.topic_drift) > 0

    def test_no_topic_drift(self, analyzer):
        turns = [
            ConversationTurn(role="user", content="讨论技术架构设计", turn_index=0),
            ConversationTurn(role="user", content="继续讨论技术架构优化", turn_index=1),
        ]
        ctx = analyzer.analyze_context(turns)
        assert len(ctx.topic_drift) == 0

    def test_summary_builds_from_turns(self, analyzer):
        turns = [
            ConversationTurn(role="user", content="讨论项目进展。", turn_index=0),
            ConversationTurn(role="assistant", content="项目进展顺利。", turn_index=1),
        ]
        ctx = analyzer.analyze_context(turns)
        assert "项目" in ctx.summary


# --- is_conversation_format ---

class TestIsConversationFormat:

    def test_delegates_to_detect(self, analyzer):
        text = "用户：你好\n助手：你好"
        assert analyzer.is_conversation_format(text) == analyzer.detect_conversation(text)


# --- _extract_keywords (static) ---

class TestExtractKeywords:

    def test_chinese_keywords(self):
        kw = ConversationAnalyzer._extract_keywords("技术架构设计优化")
        assert "技术" in kw or "架构" in kw

    def test_english_keywords(self):
        kw = ConversationAnalyzer._extract_keywords("system architecture design")
        assert "system" in kw

    def test_empty_string(self):
        kw = ConversationAnalyzer._extract_keywords("")
        assert len(kw) == 0

    def test_mixed_languages(self):
        kw = ConversationAnalyzer._extract_keywords("使用React框架开发")
        assert "react" in kw
