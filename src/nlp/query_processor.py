"""
Query Processor - Query rewriting and routing engine.

Uses HanLP for:
- Core entity extraction
- Time range identification
- Relation type identification
- Query expansion (rule-based, not LLM)

This module does NOT call any LLM APIs - completely LLM-free.
"""

import calendar
import logging
import re
from datetime import datetime, timedelta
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

    VERB_EXPANSIONS = {
        "查看": ["查询", "搜索", "检索"],
        "修改": ["更改", "更新", "变更"],
        "添加": ["新增", "增加"],
        "删除": ["移除", "清除"],
        "安装": ["部署", "配置"],
        "启动": ["运行", "开启"],
    }

    ENTITY_TYPE_EXPANSIONS = {
        "PERSON": ["人名", "人物"],
        "LOCATION": ["地点", "位置"],
        "ORGANIZATION": ["组织", "公司", "机构"],
    }

    LIST_KEYWORDS = {"哪些", "所有", "列表", "分别", "各个", "多次"}
    TIME_KEYWORDS = {"今天", "昨天", "上周", "本月", "最近", "之前", "之后", "以来"}
    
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
            return {"original": query, "entities": [], "actions": [], "time_range": None, "rewritten": query, "filters": {}, "intent": {"intent": "fact_query", "confidence": 0.0}}

        intent = self.classify_intent(query)
        entities = self.extract_core_entities(query)
        actions = self.extract_actions(query)
        time_range = self.extract_time_range(query)
        rewritten = self.rewrite_query(query, entities)
        filters = self.build_filters(entities, time_range, actions)

        return {
            "original": query,
            "entities": entities,
            "actions": actions,
            "time_range": time_range,
            "rewritten": rewritten,
            "filters": filters,
            "intent": intent,
        }
    
    def classify_intent(self, query: str) -> dict:
        has_question = "？" in query or "?" in query
        if any(kw in query for kw in self.LIST_KEYWORDS) and has_question:
            return {"intent": "list_query", "confidence": 0.9}
        if any(kw in query for kw in self.TIME_KEYWORDS) and not any(kw in query for kw in self.LIST_KEYWORDS):
            return {"intent": "time_query", "confidence": 0.85}
        entities_raw = self.hanlp.extract_entities(query)
        if len(entities_raw) >= 2:
            return {"intent": "relation_query", "confidence": 0.8}
        return {"intent": "fact_query", "confidence": 0.6}

    def extract_core_entities(self, text: str) -> list[str]:
        """
        Extract core entities using NER.
        
        Returns:
            List of entity strings
        """
        entities_raw = self.hanlp.extract_entities(text)
        return [entity for entity, etype, conf in entities_raw]
    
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
        for time_word, mapping in self.TIME_MAPPINGS.items():
            if time_word in text:
                return {"type": mapping[0], "value": mapping[1], "match": time_word}

        today = datetime.now().date()

        m = re.search(r"最近(\d+)(天|周|月)", text)
        if m:
            n = int(m.group(1))
            unit = m.group(2)
            if unit == "天":
                start = today - timedelta(days=n)
            elif unit == "周":
                start = today - timedelta(weeks=n)
            else:
                start = today - timedelta(days=n * 30)
            return {"type": "range", "start": start.isoformat(), "end": today.isoformat()}

        m = re.search(r"(\d+)天内", text)
        if m:
            n = int(m.group(1))
            start = today - timedelta(days=n)
            return {"type": "range", "start": start.isoformat(), "end": today.isoformat()}

        m = re.search(r"(.+?)(之前|以前)", text)
        if m:
            ref_text = m.group(1).strip()
            ref_date = self._parse_ref_date(ref_text, today)
            if ref_date:
                return {"type": "range", "start": None, "end": ref_date.isoformat()}

        m = re.search(r"(.+?)(之后|以后)", text)
        if m:
            ref_text = m.group(1).strip()
            ref_date = self._parse_ref_date(ref_text, today)
            if ref_date:
                return {"type": "range", "start": ref_date.isoformat(), "end": None}

        m = re.search(r"从(.+?)[到至](.+?)[的]?$", text)
        if m:
            start_text = m.group(1).strip()
            end_text = m.group(2).strip().rstrip("的")
            start_date = self._parse_ref_date(start_text, today)
            end_date = self._parse_ref_date(end_text, today)
            if start_date or end_date:
                return {"type": "range", "start": start_date.isoformat() if start_date else None, "end": end_date.isoformat() if end_date else None}

        patterns = [
            r"(\d{4})[年/-](\d{1,2})",
            r"(\d{4})年",
        ]
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                return {"type": "date", "match": match.group(0)}

        return None

    def _parse_ref_date(self, text: str, today: datetime.date) -> Optional[datetime.date]:
        if not text:
            return None
        for time_word, mapping in self.TIME_MAPPINGS.items():
            if time_word in text:
                unit, offset = mapping
                if unit == "days":
                    return today + timedelta(days=offset)
                elif unit == "weeks":
                    return today + timedelta(weeks=offset)
                elif unit == "months":
                    month = today.month + offset
                    year = today.year
                    while month > 12:
                        month -= 12
                        year += 1
                    while month < 1:
                        month += 12
                        year -= 1
                    max_day = calendar.monthrange(year, month)[1]
                    day = min(today.day, max_day)
                    return today.replace(year=year, month=month, day=day)
                elif unit == "years":
                    return today.replace(year=today.year + offset)
        m = re.search(r"(\d{4})[年/-](\d{1,2})", text)
        if m:
            return today.replace(year=int(m.group(1)), month=int(m.group(2)), day=1)
        m = re.search(r"(\d{4})年", text)
        if m:
            return today.replace(year=int(m.group(1)), month=1, day=1)
        return None
    
    def rewrite_query(self, query: str, entities: list[str]) -> str:
        expanded = set([query])
        expansion_candidates = []

        for entity in entities:
            if entity in self.SYNONYMS:
                expanded.update(self.SYNONYMS[entity])
            for key, synonyms in self.SYNONYMS.items():
                if key in entity or entity in key:
                    expanded.update(synonyms)

        entities_raw = self.hanlp.extract_entities(query)
        for entity_text, etype, conf in entities_raw:
            if etype in self.ENTITY_TYPE_EXPANSIONS:
                for exp_word in self.ENTITY_TYPE_EXPANSIONS[etype]:
                    expansion_candidates.append((exp_word, conf))

        for verb, expansions in self.VERB_EXPANSIONS.items():
            if verb in query:
                for exp_word in expansions:
                    expansion_candidates.append((exp_word, 0.7))

        expansion_candidates.sort(key=lambda x: x[1], reverse=True)
        for word, _ in expansion_candidates[:8]:
            expanded.add(word)

        parts = list(expanded)
        rewritten = " OR ".join(parts[:5])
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