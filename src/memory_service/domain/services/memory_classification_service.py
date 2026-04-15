from __future__ import annotations

"""Memory classification service.

Extracts request type intent from a user query using simple keyword
detection with a fallback to a lightweight LLM-based heuristic when
the intent is ambiguous.
"""

from typing import Optional

from memory_service.core.constants import RequestType


class MemoryClassificationService:
    # 简单中英文关键词，保持与编排器中的规则一致
    _WRITE_KEYWORDS = [
        "记住",
        "保存",
        "记录",
        "添加",
        "写入",
        "存储",
        "记下",
        "记忆",
    ]
    _QUERY_KEYWORDS = [
        "什么",
        "是什么",
        "如何",
        "怎么",
        "为什么",
        "what",
        "how",
        "why",
    ]

    def classify_request(self, query: str) -> RequestType:
        """Classify a request into READ/WRITE or a fallback MIXED category.

        This method is stateless and relies purely on keyword matching.
        If no clear intent is detected, falls back to a lightweight
        heuristic (MIXED) which the orchestrator can interpret.
        """
        if query is None:
            return RequestType.MIXED

        q = query.strip()
        if self._detect_write_intent(q):
            return RequestType.WRITE
        if self._detect_query_intent(q):
            return RequestType.QUERY  # 使用查询类型的常规处理

        # Fallback: 作为最小风险的默认，转为 MIXED，后续由上层再判断
        return RequestType.MIXED

    def _detect_write_intent(self, query: str) -> bool:
        lower = query.lower()
        for w in self._WRITE_KEYWORDS:
            if w in lower:
                return True
        return False

    def _detect_query_intent(self, query: str) -> bool:
        lower = query.lower()
        for w in self._QUERY_KEYWORDS:
            if w in lower:
                return True
        return False

    def _detect_language(self, text: str) -> str:
        # 简易语言检测：检测是否包含中文字符
        if any("\u4e00" <= ch <= "\u9fff" for ch in (text or "")):
            return "zh"
        return "en"
