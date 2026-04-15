"""Query value object with preprocessing for text inputs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Query:
    raw_text: str
    normalized_text: str
    language: str  # e.g. 'en' or 'zh'
    query_type: str  # 'question' or 'statement' (or other hints)

    @staticmethod
    def _normalize(text: str) -> str:
        return " ".join(text.strip().split())

    @staticmethod
    def _detect_language(text: str) -> str:
        # Simple heuristic: Chinese character presence -> zh, else en
        for ch in text:
            if '\u4e00' <= ch <= '\u9fff':
                return "zh"
        return "en"

    @staticmethod
    def _detect_type(text: str) -> str:
        t = text.strip()
        lower = t.lower()
        if t.endswith("?"):
            return "question"
        question_starts = ("what", "where", "who", "when", "why", "how", "do", "does", "did", "is", "are", "will", "can", "could", "should")
        if any(lower.startswith(pref) for pref in question_starts):
            return "question"
        return "statement"

    @classmethod
    def from_text(cls, text: str) -> "Query":
        normalized = cls._normalize(text)
        language = cls._detect_language(text)
        qtype = cls._detect_type(text)
        return cls(raw_text=text, normalized_text=normalized, language=language, query_type=qtype)

    def to_dict(self) -> dict:
        return {
            "raw_text": self.raw_text,
            "normalized_text": self.normalized_text,
            "language": self.language,
            "query_type": self.query_type,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Query":
        return cls(
            raw_text=d["raw_text"],
            normalized_text=d["normalized_text"],
            language=d["language"],
            query_type=d["query_type"],
        )
