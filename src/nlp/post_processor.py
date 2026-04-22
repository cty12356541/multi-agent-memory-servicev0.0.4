"""
Post-Processor - NLP post-processing pipeline for recall results.

Pipeline:
1. Clean text (Regex去除噪声, HTML解析)
2. Deduplicate (相似度 > 0.85 视为重复)
3. Rerank (按重要性排序)
4. Extract summary (抽取式摘要, 无生成)
5. Format output (高亮, JSON, 元数据)

This module does NOT call any LLM APIs - completely LLM-free.
"""

import logging
import re
from datetime import datetime
from html import unescape

import jieba

logger = logging.getLogger(__name__)


class PostProcessor:

    def __init__(self, similarity_threshold: float = 0.75):
        self.similarity_threshold = similarity_threshold
        self._punct_re = re.compile(r"[^\w\s\u4e00-\u9fff]")

    def process(self, recall_results: list[dict], query: str = "", query_entities: list[str] = None, query_keywords: list[str] = None) -> list[dict]:
        if not recall_results:
            return []

        results = [self.clean_text(r) for r in recall_results]
        results = self.deduplicate(results)
        results = self.rerank_by_importance(results, query=query, query_entities=query_entities, query_keywords=query_keywords)
        results = self.extractive_summary(results)
        results = [self.format_output(r) for r in results]

        return results

    def clean_text(self, result: dict) -> dict:
        text = result.get("content", {}).get("original_text", "")
        text = re.sub(r"<[^>]+>", "", text)
        text = unescape(text)
        text = re.sub(r"\s+", " ", text).strip()
        result["content"] = result.get("content", {})
        result["content"]["original_text"] = text
        return result

    def deduplicate(self, results: list[dict]) -> list[dict]:
        if not results:
            return results

        def _token_set(text: str) -> set:
            cleaned = self._punct_re.sub("", text)
            return set(jieba.cut(cleaned)) - {" ", ""}

        def _jaccard(set_a: set, set_b: set) -> float:
            if not set_a and not set_b:
                return 1.0
            if not set_a or not set_b:
                return 0.0
            return len(set_a & set_b) / len(set_a | set_b)

        def _info_count(r: dict) -> int:
            content = r.get("content", {})
            entities = content.get("entities", []) or []
            keywords = content.get("keywords", []) or []
            return len(entities) + len(keywords)

        unique = []
        token_sets = []

        for r in results:
            text = r.get("content", {}).get("original_text", "")
            tokens = _token_set(text)
            is_dup = False
            for i, existing_tokens in enumerate(token_sets):
                if _jaccard(tokens, existing_tokens) >= self.similarity_threshold:
                    is_dup = True
                    if _info_count(r) > _info_count(unique[i]):
                        unique[i] = r
                        token_sets[i] = tokens
                    break
            if not is_dup:
                unique.append(r)
                token_sets.append(tokens)

        return unique

    def rerank_by_importance(self, results: list[dict], query: str = "", query_entities: list[str] = None, query_keywords: list[str] = None) -> list[dict]:
        query_entities = query_entities or []
        query_keywords = query_keywords or []

        if not query_keywords and not query_entities and not query:
            for r in results:
                r["_relevance_score"] = 0.0
            return results

        max_text_len = 1
        for r in results:
            text_len = len(r.get("content", {}).get("original_text", ""))
            if text_len > max_text_len:
                max_text_len = text_len

        now = datetime.now()

        for r in results:
            content = r.get("content", {})
            result_keywords = content.get("keywords", []) or []
            result_entities = content.get("entities", []) or []

            if query_keywords:
                matched_kw = sum(1 for kw in query_keywords if kw in result_keywords)
                factor_kw = matched_kw / len(query_keywords)
            else:
                factor_kw = 0.0

            if query_entities:
                matched_ent = sum(1 for ent in query_entities if ent in result_entities)
                factor_ent = matched_ent / len(query_entities)
            else:
                factor_ent = 0.0

            temporal = r.get("temporal")
            if temporal:
                try:
                    if isinstance(temporal, (int, float)):
                        ts = datetime.fromtimestamp(temporal)
                    else:
                        ts = datetime.fromisoformat(str(temporal))
                    age_days = (now - ts).total_seconds() / 86400
                    factor_time = max(0.0, 1.0 - age_days / 365.0)
                except (ValueError, TypeError, OSError):
                    factor_time = 0.5
            else:
                factor_time = 0.5

            text_len = len(content.get("original_text", ""))
            factor_len = min(text_len / max_text_len, 1.0)

            # Vector similarity factor (from metadata, default 0.0 if not available)
            factor_vector = float(r.get("metadata", {}).get("vector_similarity", 0.0) or 0.0)

            score = 0.20 * factor_kw + 0.15 * factor_ent + 0.35 * factor_vector + 0.20 * factor_time + 0.10 * factor_len
            r["_relevance_score"] = score

        return sorted(results, key=lambda x: x.get("_relevance_score", 0), reverse=True)

    def extractive_summary(self, results: list[dict], max_len: int = 200) -> list[dict]:
        if not results:
            return results

        for r in results:
            text = r.get("content", {}).get("original_text", "")
            if not text:
                r.setdefault("content", {})["summary"] = ""
                continue

            sentences = re.split(r"[。！？!?]", text)
            sentences = [s.strip() for s in sentences if s.strip()]

            if not sentences:
                r.setdefault("content", {})["summary"] = ""
                continue

            keywords = r.get("content", {}).get("keywords", []) or []

            sentence_weights = []
            for idx, sent in enumerate(sentences):
                if idx == 0:
                    pos_weight = 0.3
                elif idx == 1:
                    pos_weight = 0.2
                else:
                    pos_weight = 0.1

                words = list(jieba.cut(sent))
                word_count = len(words) if words else 1
                kw_count = sum(1 for w in words if w in keywords)
                kw_density = kw_count / word_count

                weight = pos_weight + kw_density
                sentence_weights.append((idx, sent, weight))

            ranked = sorted(sentence_weights, key=lambda x: x[2], reverse=True)

            selected_indices = []
            total_len = 0
            for idx, sent, _ in ranked:
                if total_len + len(sent) > max_len:
                    continue
                selected_indices.append(idx)
                total_len += len(sent)
                if total_len >= max_len:
                    break

            selected_indices.sort()
            summary = "".join(sentences[i] for i in selected_indices)

            r["content"]["summary"] = summary

        return results

    def format_output(self, result: dict) -> dict:
        content = result.get("content", {})
        original = content.get("original_text", "")

        entities = content.get("entities", [])
        highlighted = original

        for entity in entities[:5]:
            if entity in highlighted:
                highlighted = highlighted.replace(
                    entity, f"<mark>{entity}</mark>"
                )

        content["original_text"] = highlighted
        content["highlighted_text"] = highlighted

        result["formatted"] = True
        return result
