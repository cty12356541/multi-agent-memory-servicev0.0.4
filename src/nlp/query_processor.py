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
        "报错": ["错误", "异常", "失败", "Crash", "bug"],
        "配置": ["设置", "参数", "option", "config"],
        "优化": ["调优", "性能提升", "提升速度"],
        "安装": ["部署", "搭建", "setup", "install"],
        "更新": ["升级", "upgrade", "刷新"],
        "删除": ["移除", "去掉", "清除"],
        "查询": ["搜索", "查找", "获取", "检索"],
        # Industrial domain synonyms
        "数控": ["CNC", "数控系统", "数控机床"],
        "伺服": ["伺服电机", "伺服驱动", "伺服驱动器"],
        "变频器": ["变频", "inverter", "VFD"],
        "机器人": ["机械臂", "工业机器人", "robot"],
        "PLC": ["可编程逻辑控制器", "控制器"],
        "传感器": ["sensor", "检测器", "变送器"],
        "通信": ["通讯", "总线", "协议"],
        "焊接": ["焊接机器人", "弧焊", "点焊"],
        "检测": ["检验", "测量", "监测", "质量检测"],
        "维护": ["保养", "维修", "维护保养"],
        "报警": ["警报", "告警", "故障"],
        "加工": ["制造", "切削", "铣削", "车削"],
        "精度": ["准确度", "精确度", "误差"],
        "控制": ["控制器", "控制系统", "调控"],
        "编程": ["程序", "编程语言", "代码"],
    }

    VERB_EXPANSIONS = {
        "查看": ["查询", "搜索", "检索"],
        "修改": ["更改", "更新", "变更"],
        "添加": ["新增", "增加"],
        "删除": ["移除", "清除"],
        "安装": ["部署", "配置"],
        "启动": ["运行", "开启"],
        "控制": ["调节", "管理", "操控"],
        "检测": ["测量", "检查", "监测"],
        "维护": ["保养", "维修"],
        "优化": ["调优", "改进", "改善"],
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

        # Single HanLP call: tok + pos + ner (was two separate calls)
        cached_entities, cached_tokens = self._extract_entities_and_tokens(query)

        intent = self.classify_intent(query, cached_entities)
        entities = [entity for entity, etype, conf in cached_entities]
        actions = self._extract_actions_from_tokens(cached_tokens)
        time_range = self.extract_time_range(query)
        rewritten = self.rewrite_query(query, cached_entities)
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

    def _extract_entities_and_tokens(self, text: str) -> tuple[list, list[tuple[str, str]]]:
        """
        Extract both entities and POS-tagged tokens in a single HanLP call.

        Returns:
            Tuple of (entities_list, tokens_list) where:
            - entities_list: [(entity, type, confidence), ...]
            - tokens_list: [(word, pos_tag), ...]
        """
        try:
            engine = self.hanlp
            if not engine._loaded:
                engine.load()

            result = engine._mtl(text, tasks=["tok", "pos", "ner"])

            # Parse tokens with POS
            tok_key = [k for k in result.keys() if k.startswith("tok")][0]
            pos_key = [k for k in result.keys() if k.startswith("pos")][0]
            tokens = list(zip(result[tok_key], result[pos_key]))

            # Parse entities
            ner_key = [k for k in result.keys() if k.startswith("ner")][0]
            ner_output = result[ner_key]
            entities = []
            for item in ner_output:
                if isinstance(item, tuple) and len(item) >= 2:
                    from .hanlp_engine import TYPE_MAP
                    entity_text = item[0]
                    raw_type = item[1]
                    unified_type = TYPE_MAP.get(raw_type, raw_type)
                    confidence = engine._compute_confidence(entity_text, unified_type)
                    entities.append((entity_text, unified_type, confidence))

            # Add custom entities
            for word, entity_type in engine._custom_entities.items():
                if word in text:
                    already_found = any(e == word for e, _, _ in entities)
                    if not already_found:
                        entities.append((word, entity_type, 0.7))

            return entities, tokens
        except Exception as e:
            logger.warning(f"Combined NLP extraction failed: {e}")
            # Fallback to separate calls
            entities = self.hanlp.extract_entities(text)
            tokens = self.hanlp.tokenize(text)
            return entities, tokens

    # HanLP CTB verb POS tags
    VERB_POS = {"VV", "VC", "VE", "VA", "VCD", "VSB", "VNV", "VPT", "VRD", "VCP"}

    def _extract_actions_from_tokens(self, tokens: list[tuple[str, str]]) -> list[str]:
        """Extract action verbs from pre-computed POS-tagged tokens."""
        return [word for word, pos in tokens if pos in self.VERB_POS]

    @classmethod
    def batch_process(cls, queries: list[str]) -> list[dict]:
        """
        Batch process multiple queries using HanLP batch API.

        Processes all queries in a single GPU batch call for maximum throughput.

        Args:
            queries: List of query strings

        Returns:
            List of processed query dicts (same format as process())
        """
        if not queries:
            return []

        processor = cls()
        engine = processor.hanlp
        if not engine._loaded:
            engine.load()

        # Batch NER extraction (single GPU call)
        try:
            batch_results = engine.batch_extract_parallel(queries, extract_relations=False)
        except Exception:
            batch_results = [engine._extract_single(q, False) for q in queries]

        results = []
        for query, nlp in zip(queries, batch_results):
            if not query:
                results.append({
                    "original": query, "entities": [], "actions": [],
                    "time_range": None, "rewritten": query, "filters": {},
                    "intent": {"intent": "fact_query", "confidence": 0.0},
                })
                continue

            entities_raw = nlp.get("entities", []) if isinstance(nlp, dict) else []
            entities = [e[0] if isinstance(e, tuple) else e for e in entities_raw]

            # Get tokens for verb extraction (lightweight second call)
            try:
                tokens = engine.tokenize(query)
                actions = [word for word, pos in tokens if pos in cls.VERB_POS]
            except Exception:
                actions = []

            intent = processor.classify_intent(query, entities_raw)
            time_range = processor.extract_time_range(query)
            rewritten = processor.rewrite_query(query, entities_raw)
            filters = processor.build_filters(entities, time_range, actions)

            results.append({
                "original": query,
                "entities": entities,
                "actions": actions,
                "time_range": time_range,
                "rewritten": rewritten,
                "filters": filters,
                "intent": intent,
            })

        return results
    
    def classify_intent(self, query: str, entities: Optional[list] = None) -> dict:
        has_question = "？" in query or "?" in query
        if any(kw in query for kw in self.LIST_KEYWORDS) and has_question:
            return {"intent": "list_query", "confidence": 0.9}
        if any(kw in query for kw in self.TIME_KEYWORDS) and not any(kw in query for kw in self.LIST_KEYWORDS):
            return {"intent": "time_query", "confidence": 0.85}
        entities_raw = entities if entities is not None else self.hanlp.extract_entities(query)
        if len(entities_raw) >= 2:
            return {"intent": "relation_query", "confidence": 0.8}
        return {"intent": "fact_query", "confidence": 0.6}

    def extract_core_entities(self, text: str, entities: Optional[list] = None) -> list[str]:
        """
        Extract core entities using NER.

        Args:
            text: Input text
            entities: Optional pre-computed entities list for caching

        Returns:
            List of entity strings
        """
        entities_raw = entities if entities is not None else self.hanlp.extract_entities(text)
        return [entity for entity, etype, conf in entities_raw]

    def extract_actions(self, text: str) -> list[str]:
        """
        Extract action verbs from query using HanLP CTB POS tags.

        Returns:
            List of action verbs
        """
        tokens = self.hanlp.tokenize(text)
        return [word for word, pos in tokens if pos in self.VERB_POS]
    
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
    
    def rewrite_query(self, query: str, entities: Optional[list] = None) -> str:
        """
        Rewrite query with synonyms and expansions.

        Returns the original query with expansion terms appended (space-separated).
        This format works better for keyword matching layers.
        """
        expanded_parts = [query]
        expansion_candidates = []

        entities_raw = entities if entities is not None else self.hanlp.extract_entities(query)
        entity_strings = [entity for entity, etype, conf in entities_raw] if entities_raw else []

        for entity in entity_strings:
            for key, synonyms in self.SYNONYMS.items():
                if key in entity or entity in key:
                    expansion_candidates.extend([(s, 0.8) for s in synonyms])

        for entity_text, etype, conf in entities_raw:
            if etype in self.ENTITY_TYPE_EXPANSIONS:
                for exp_word in self.ENTITY_TYPE_EXPANSIONS[etype]:
                    expansion_candidates.append((exp_word, conf))

        for verb, expansions in self.VERB_EXPANSIONS.items():
            if verb in query:
                for exp_word in expansions:
                    expansion_candidates.append((exp_word, 0.7))

        # Check query text for direct synonym matches
        for key, synonyms in self.SYNONYMS.items():
            if key in query:
                expansion_candidates.extend([(s, 0.6) for s in synonyms])

        expansion_candidates.sort(key=lambda x: x[1], reverse=True)
        seen_expansions = set()
        for word, _ in expansion_candidates[:8]:
            if word not in seen_expansions and word not in query:
                expanded_parts.append(word)
                seen_expansions.add(word)

        return " ".join(expanded_parts)
    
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