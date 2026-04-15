"""
Chinese / mixed text keyword extraction for recall and inverted index.

Uses jieba for CJK; keeps ASCII alphanumeric tokens from the raw text.
"""

from __future__ import annotations

import re
from typing import List, Set

import jieba

_DEFAULT_STOPWORDS: Set[str] = {
    "的",
    "是",
    "在",
    "和",
    "与",
    "或",
    "了",
    "吗",
    "呢",
    "什么",
    "怎么",
    "如何",
    "哪些",
    "一个",
    "这个",
    "那个",
    "what",
    "how",
    "the",
    "is",
    "a",
    "an",
    "to",
    "of",
    "in",
    "on",
    "for",
}


def extract_keywords(text: str) -> List[str]:
    """
    Tokenize for keyword / inverted-index use. Order preserved, duplicates removed.
    """
    if not text or not text.strip():
        return []

    stop = _DEFAULT_STOPWORDS
    seen: Set[str] = set()
    out: List[str] = []

    for m in re.finditer(r"[A-Za-z][A-Za-z0-9_]*|[0-9]+", text):
        w = m.group(0).lower()
        if len(w) > 1 and w not in stop and w not in seen:
            seen.add(w)
            out.append(w)

    for tok in jieba.lcut(text):
        t = tok.strip()
        if len(t) <= 1:
            continue
        tl = t.lower()
        if tl in stop:
            continue
        if t in seen or tl in seen:
            continue
        seen.add(t)
        out.append(t)

    return out
