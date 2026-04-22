"""
Chinese / mixed text keyword extraction for recall and inverted index.

Uses jieba for CJK; keeps ASCII alphanumeric tokens from the raw text.
Supports industrial model numbers like S7-1500, FC-302, 840D, 0i-MF, IRB 5500.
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

# Model-number patterns: S7-1500, FC-302, 0i-MF, R-2000iC, IRB 5500, 840D, etc.
_MODEL_NUM_RE = re.compile(
    r"[A-Za-z]?\d+[A-Za-z]?[-][A-Za-z0-9]+"       # S7-1500, FC-302, 0i-MF
    r"|[A-Za-z]+-\d+[A-Za-z]*"                       # R-2000iC, Xbar-R
    r"|[A-Za-z][A-Za-z0-9]*\d+[A-Za-z]*"             # 840D, TNC640, MR-J5, 0i-MF
    r"|[A-Za-z][A-Za-z0-9_]*"                         # plain ASCII words
    r"|\d+",
    re.UNICODE,
)


def extract_keywords(text: str) -> List[str]:
    """
    Tokenize for keyword / inverted-index use. Order preserved, duplicates removed.
    Supports industrial model numbers with hyphens and mixed alpha-numeric patterns.
    """
    if not text or not text.strip():
        return []

    stop = _DEFAULT_STOPWORDS
    seen: Set[str] = set()
    out: List[str] = []

    # Phase 1: extract model numbers and ASCII words via regex
    for m in _MODEL_NUM_RE.finditer(text):
        raw = m.group(0)
        w = raw.lower()
        if len(w) > 1 and w not in stop and w not in seen:
            seen.add(w)
            out.append(w)  # lowercase for consistent keyword matching

    # Phase 2: Chinese segmentation via jieba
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
