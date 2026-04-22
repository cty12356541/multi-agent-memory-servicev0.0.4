from __future__ import annotations

import logging
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import List

logger = logging.getLogger(__name__)


@dataclass
class HierarchicalSummary:
    doc_summary: str
    chunk_summaries: List[str] = field(default_factory=list)
    total_chunks: int = 0


class HierarchicalSummarizer:
    def __init__(self, max_chunk_summary_len: int = 100, max_doc_summary_len: int = 200):
        self.max_chunk_summary_len = max_chunk_summary_len
        self.max_doc_summary_len = max_doc_summary_len
        self._sentence_re = re.compile(r"[。！？！？.!?]+")
        self._word_re = re.compile(
            r"""[\s,，、；;：:（）()\"'\u201c\u201d\u2018\u2019【】\[\]{}<>《》·…—\-_]+"""
        )

    def _split_sentences(self, text: str) -> List[str]:
        parts = self._sentence_re.split(text)
        return [s.strip() for s in parts if s.strip()]

    def _tokenize_words(self, text: str) -> List[str]:
        tokens = self._word_re.split(text)
        return [t for t in tokens if t]

    def _compute_word_freq(self, text: str) -> Counter:
        words = self._tokenize_words(text)
        return Counter(words)

    def extract_key_sentences(self, text: str, top_n: int = 3) -> List[str]:
        sentences = self._split_sentences(text)
        if not sentences:
            return []

        word_freq = self._compute_word_freq(text)
        max_freq = max(word_freq.values()) if word_freq else 1

        scored: List[tuple] = []
        for idx, sent in enumerate(sentences):
            if idx == 0:
                pos_weight = 1.0
            elif idx == 1:
                pos_weight = 0.8
            else:
                pos_weight = 0.5

            sent_words = self._tokenize_words(sent)
            if not sent_words:
                scored.append((idx, sent, pos_weight))
                continue

            tf_score = 0.0
            for w in sent_words:
                if w in word_freq:
                    tf_score += word_freq[w] / max_freq
            tf_score /= len(sent_words)

            total_score = pos_weight + tf_score
            scored.append((idx, sent, total_score))

        scored.sort(key=lambda x: x[2], reverse=True)
        top = scored[:top_n]
        top.sort(key=lambda x: x[0])
        return [s for _, s, _ in top]

    def summarize_chunk(self, chunk_text: str) -> str:
        if not chunk_text or not chunk_text.strip():
            return ""

        key_sents = self.extract_key_sentences(chunk_text, top_n=3)
        summary = "".join(key_sents)

        if len(summary) > self.max_chunk_summary_len:
            summary = summary[: self.max_chunk_summary_len]

        return summary

    def summarize_document(self, chunks: List[str]) -> str:
        if not chunks:
            return ""

        chunk_summaries: List[str] = []
        for chunk in chunks:
            cs = self.summarize_chunk(chunk)
            if cs:
                chunk_summaries.append(cs)

        if not chunk_summaries:
            return ""

        combined = "".join(chunk_summaries)
        key_sents = self.extract_key_sentences(combined, top_n=5)
        summary = "".join(key_sents)

        if len(summary) > self.max_doc_summary_len:
            summary = summary[: self.max_doc_summary_len]

        return summary

    def generate_hierarchical_summary(self, text: str, chunks: List[str]) -> HierarchicalSummary:
        if not chunks:
            chunks = [text] if text else []

        chunk_summaries = [self.summarize_chunk(c) for c in chunks]
        chunk_summaries = [cs for cs in chunk_summaries if cs]

        doc_summary = self.summarize_document(chunks)

        return HierarchicalSummary(
            doc_summary=doc_summary,
            chunk_summaries=chunk_summaries,
            total_chunks=len(chunks),
        )
