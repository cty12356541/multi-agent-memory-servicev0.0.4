"""
Query Processor - Query rewriting and routing engine.

Uses HanLP for:
- Core entity extraction
- Time range identification
- Relation type identification
- Query expansion (rule-based, not LLM)

This module does NOT call any LLM APIs - completely LLM-free.
"""

import logging
import re
from typing import Optional

from .hanlp_engine import get_hanlp_engine

logger = logging.getLogger(__name__)


class QueryProcessor:
    """
    Process and rewrite user queries.
    
    Pipeline:
    1. PoS analysis - extract core entities (nouns), actions (verbs)
    2. Time identification - extract temporal keywords
    3. Relation parsing - determine query intent
    4. Query expansion - add synonyms (rule-based)
    5. Build filters - construct multi-dimensional filters
    """
    
    # Common synonyms for expansion (rule-based, not LLM)
    SYNONYMS = {
        "修复": ["解决", "处理", "排查", "排除"],
        "网络": ["网卡", "网线", "internet", "连接"],
        "服务器": ["server", "服务端", "主机"],
        "报错": ["错误", "异常", "失败", " Crash", "bug"],
        "配置": ["设置", "参数", "option", "config"],
        "优化": ["调优", "性能提升", "提升速度"],
        "安装": ["部署", "搭建", "setup", "install"],
        "更新": ["升级", "upgrade", "刷新"],
        "删除": ["移除", "去掉", "清除"],
        "查询": ["搜索", "查找", "获取", "检索"],
    }
    
    # Time pattern mappings
    TIME_MAPPINGS = {
        "今天": ("days", 0),
        "昨天": ("days", -1),
        "前天": ("days", -2),
        "明天": ("days", 1),
        "后天": ("days", 2),
        "上周": ("weeks", -1),
        "本周": ("weeks", 0),
        "下周": ("weeks", 1),
        "上月": ("months", -1),
        "本月": ("months", 0),
        "下月": ("months", 1),
        "去年": ("years", -1),
        "今年": ("years", 0),
        "明年": ("years", 1),
    }
    
    def __init__(self, hanlp_model: str = "bi-lstm-crf"):
        """
        Initialize query processor.
        
        Args:
            hanlp_model: HanLP model
        """
        self.hanlp = get_hanlp_engine(hanlp_model)
    
    def process(self, query: str) -> dict:
        """
        Process user query.
        
        Args:
            query: User query string
            
        Returns:
            Processed query dict:
            {
                "original": "original query",
                "entities": ["核心实体"],
                "actions": ["动作"],
                "time_range": {"type": "days", "value": -1},
                "rewritten": "expanded query",
                "filters": {"entity": [...], "time": {...}, "relation": [...]}
            }
        """
        if not query:
            return {"original": query, "entities": [], "actions": [], "time_range": None, "rewritten": query, "filters": {}}
        
        # Step 1: Core entity extraction
        entities = self.extract_core_entities(query)
        
        # Step 2: Action extraction
        actions = self.extract_actions(query)
        
        # Step 3: Time range
        time_range = self.extract_time_range(query)
        
        # Step 4: Query expansion
        rewritten = self.rewrite_query(query, entities)
        
        # Step 5: Build filters
        filters = self.build_filters(entities, time_range, actions)
        
        return {
            "original": query,
            "entities": entities,
            "actions": actions,
            "time_range": time_range,
            "rewritten": rewritten,
            "filters": filters,
        }
    
    def extract_core_entities(self, text: str) -> list[str]:
        """
        Extract core entities using NER.
        
        Returns:
            List of entity strings
        """
        entities_raw = self.hanlp.extract_entities(text)
        
        # Extract just the entity names
        return [entity for entity, _ in entities_raw]
    
    def extract_actions(self, text: str) -> list[str]:
        """
        Extract action verbs from query.
        
        Returns:
            List of action verbs
        """
        tokens = self.hanlp.tokenize(text)
        
        # Extract verbs (v, vv tag)
        actions = []
        for word, pos in tokens:
            if pos in ["v", "vv", "vd"]:
                actions.append(word)
        
        return actions
    
    def extract_time_range(self, text: str) -> Optional[dict]:
        """
        Extract time range from query.
        
        Returns:
            Dict with type and value, e.g. {"type": "days", "value": -1}
        """
        # Check each time word
        for time_word, mapping in self.TIME_MAPPINGS.items():
            if time_word in text:
                return {"type": mapping[0], "value": mapping[1], "match": time_word}
        
        # Also try regex for numeric dates
        import re
        patterns = [
            r"(\d{4})[年/-](\d{1,2})",  # 2023-05
            r"(\d{4})年",  # 2023年
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                return {"type": "date", "match": match.group(0)}
        
        return None
    
    def rewrite_query(self, query: str, entities: list[str]) -> str:
        """
        Expand query using synonyms and related terms.
        
        Uses rule-based expansion (NOT LLM).
        """
        expanded = set([query])
        
        for entity in entities:
            # Add synonyms
            if entity in self.SYNONYMS:
                expanded.update(self.SYNONYMS[entity])
            
            # Also check for partial matches
            for key, synonyms in self.SYNONYMS.items():
                if key in entity or entity in key:
                    expanded.update(synonyms)
        
        # Join expansions with OR
        parts = list(expanded)
        rewritten = " OR ".join(parts[:5])  # Limit to 5 parts
        
        return rewritten
    
    def build_filters(
        self, 
        entities: list[str], 
        time_range: Optional[dict],
        actions: list[str]
    ) -> dict:
        """
        Build multi-dimensional filters.
        
        Returns:
            Filter dict for storage queries
        """
        filters = {
            "entities": entities,
            "time": time_range,
            "relation_type": actions,
        }
        
        return filters


def process_query(query: str) -> dict:
    """
    Convenience function.
    
    Args:
        query: User query
        
    Returns:
        Processed query dict
    """
    processor = QueryProcessor()
    return processor.process(query)