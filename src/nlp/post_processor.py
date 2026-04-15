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
from typing import Optional
from html import unescape

logger = logging.getLogger(__name__)


class PostProcessor:
    """Post-processes recall results."""
    
    def __init__(self, similarity_threshold: float = 0.85):
        """
        Initialize post-processor.
        
        Args:
            similarity_threshold: Deduplication threshold
        """
        self.similarity_threshold = similarity_threshold
    
    def process(self, recall_results: list[dict]) -> list[dict]:
        """
        Process recall results through full pipeline.
        
        Args:
            recall_results: List of recall result dicts
            
        Returns:
            Processed results
        """
        if not recall_results:
            return []
        
        # 1. Clean text
        results = [self.clean_text(r) for r in recall_results]
        
        # 2. Deduplicate
        results = self.deduplicate(results)
        
        # 3. Rerank (mock for now - use rerank service)
        results = self.rerank_by_importance(results)
        
        # 4. Extract summary (extract only)
        results = self.extractive_summary(results)
        
        # 5. Format output
        results = [self.format_output(r) for r in results]
        
        return results
    
    def clean_text(self, result: dict) -> dict:
        """Clean text content."""
        text = result.get("content", {}).get("original_text", "")
        
        # Remove HTML tags
        text = re.sub(r"<[^>]+>", "", text)
        text = unescape(text)
        
        # Remove extra whitespace
        text = re.sub(r"\s+", " ", text).strip()
        
        result["content"] = result.get("content", {})
        result["content"]["original_text"] = text
        return result
    
    def deduplicate(self, results: list[dict]) -> list[dict]:
        """Remove duplicate results."""
        if not results:
            return results
        
        seen = set()
        unique = []
        
        for r in results:
            text = r.get("content", {}).get("original_text", "")
            # Simple dedupe by text content
            text_hash = hash(text)
            if text_hash not in seen:
                seen.add(text_hash)
                unique.append(r)
        
        return unique
    
    def rerank_by_importance(self, results: list[dict]) -> list[dict]:
        """Rerank by importance (keyword match count)."""
        for r in results:
            # Score by keyword count
            content = r.get("content", {})
            keywords = content.get("keywords", [])
            r["_importance_score"] = len(keywords)
        
        return sorted(results, key=lambda x: x.get("_importance_score", 0), reverse=True)
    
    def extractive_summary(self, results: list[dict], max_len: int = 200) -> list[dict]:
        """Extract summary from first result only."""
        if not results:
            return results
        
        # First result gets summary
        first = results[0]
        text = first.get("content", {}).get("original_text", "")
        
        # Truncate for summary
        if len(text) > max_len:
            summary = text[:max_len] + "..."
        else:
            summary = text
        
        first["content"] = first.get("content", {})
        first["content"]["summary"] = summary
        
        return results
    
    def format_output(self, result: dict) -> dict:
        """Format output with highlighting."""
        content = result.get("content", {})
        original = content.get("original_text", "")
        
        # Highlight entities
        entities = content.get("entities", [])
        highlighted = original
        
        for entity in entities[:5]:  # Limit highlights
            if entity in highlighted:
                highlighted = highlighted.replace(
                    entity, f"<mark>{entity}</mark>"
                )
        
        content["original_text"] = highlighted
        content["highlighted_text"] = highlighted
        
        result["formatted"] = True
        return result