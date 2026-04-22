"""
RoutingEngine - Routes memory content to appropriate storage zones.

Detects data shapes in content dicts and routes them to the
correct storage backends (Redis, PostgreSQL, Qdrant, Neo4j).
"""

import re
from enum import Enum
from typing import Optional


class DataShape(str, Enum):
    """Detected data shape categories."""
    NARRATIVE = "narrative"
    FACT_TRIPLE = "fact_triple"
    ENTITY_ATTRIBUTES = "entity_attributes"
    COLLECTION = "collection"
    TEMPORAL_CHAIN = "temporal_chain"


class RoutingZone(str, Enum):
    """Storage backend routing targets."""
    REDIS = "redis"
    PG_LOG = "pg_log"
    QDRANT = "qdrant"
    NEO4J_REL = "neo4j_rel"
    NEO4J_PROP = "neo4j_prop"
    PG_FACTS = "pg_facts"


# Patterns for attribute detection
_ATTR_COLON_EQ = re.compile(r'[:：]\s*\S')
_ATTR_CN_PATTERN = re.compile(r'(?:属性|特征|性质|参数|配置|身高|体重|年龄|地址|职业|职位|公司|学历|学校|专业|电话|邮箱|名字|姓名|性别|籍贯|家乡|民族|爱好|特长|技能|性格|血型|星座|生日|出生)[:：=＝]\s*\S')

# Patterns for collection detection
_DUN_HAO = re.compile(r'[^、，,]+[、，,]')
_TIME_REF = re.compile(r'\d{4}年|\d{1,2}月|\d{1,2}日|\d{1,2}点|\d{1,2}时|今天|昨天|前天|上周|下周|本月|上月|去年|今年|刚才|之前|之后|以后|以前|最近|早上|下午|晚上|中午|凌晨|傍晚')


class ShapeDetector:
    """Detects data shapes from content dictionary fields."""

    @staticmethod
    def detect(content_dict: dict) -> list[DataShape]:
        """
        Detect all matching data shapes in the given content.

        Args:
            content_dict: Dictionary with MemCubeContent-like fields.
                          Expected keys: original_text, entities, relations,
                          temporal, keywords, etc.

        Returns:
            List of detected DataShape values. Always includes NARRATIVE as fallback.
        """
        shapes: list[DataShape] = []

        relations = content_dict.get("relations", []) or []
        original_text = content_dict.get("original_text", "") or ""
        temporal = content_dict.get("temporal")

        # FACT_TRIPLE: relations containing "->" format
        if any("->" in r for r in relations):
            shapes.append(DataShape.FACT_TRIPLE)

        # ENTITY_ATTRIBUTES: colon/equals patterns or Chinese attribute-value patterns
        if _ATTR_COLON_EQ.search(original_text) or _ATTR_CN_PATTERN.search(original_text):
            shapes.append(DataShape.ENTITY_ATTRIBUTES)

        # COLLECTION: dun-hao or comma-separated 3+ items of the same category
        dun_hao_parts = _DUN_HAO.findall(original_text)
        if len(dun_hao_parts) >= 3:
            shapes.append(DataShape.COLLECTION)
        else:
            # Fallback: comma-separated items check
            comma_parts = [p.strip() for p in original_text.split("，") if p.strip()]
            if len(comma_parts) >= 3:
                # Check if items are short and similar (same-category heuristic)
                if all(len(p) <= 15 for p in comma_parts):
                    shapes.append(DataShape.COLLECTION)

        # TEMPORAL_CHAIN: temporal is non-empty AND text contains 2+ time references
        if temporal and len(_TIME_REF.findall(original_text)) >= 2:
            shapes.append(DataShape.TEMPORAL_CHAIN)

        # NARRATIVE: always matches as default
        shapes.append(DataShape.NARRATIVE)

        return shapes


class RoutingEngine:
    """Routes content to appropriate storage zones based on shape and importance."""

    def __init__(self, shape_detector: Optional[ShapeDetector] = None):
        self._detector = shape_detector or ShapeDetector()

    def route(self, content_dict: dict, importance_score: float = 0.0) -> list[RoutingZone]:
        """
        Determine which storage zones should receive this content.

        Args:
            content_dict: Dictionary with MemCubeContent-like fields.
            importance_score: Pre-computed importance score in [0.0, 1.0].

        Returns:
            List of RoutingZone targets. Falls back to [REDIS, PG_LOG, QDRANT]
            when no positive signals are detected.
        """
        zones: list[RoutingZone] = []

        # Always route to REDIS and PG_LOG
        zones.append(RoutingZone.REDIS)
        zones.append(RoutingZone.PG_LOG)

        original_text = content_dict.get("original_text", "") or ""
        entities = content_dict.get("entities", []) or []
        relations = content_dict.get("relations", []) or []
        keywords = content_dict.get("keywords", []) or []

        # Detect shapes
        shapes = self._detector.detect(content_dict)
        shape_set = set(shapes)

        # QDRANT: importance >= 0.3 AND text length >= 20
        if importance_score >= 0.3 and len(original_text) >= 20:
            zones.append(RoutingZone.QDRANT)

        # NEO4J_REL: entities non-empty AND relations non-empty
        if entities and relations:
            zones.append(RoutingZone.NEO4J_REL)

        # NEO4J_PROP: ENTITY_ATTRIBUTES shape detected
        if DataShape.ENTITY_ATTRIBUTES in shape_set:
            zones.append(RoutingZone.NEO4J_PROP)

        # PG_FACTS: FACT_TRIPLE shape OR has SPO-style content
        has_spo = any("->" in r for r in relations)
        if DataShape.FACT_TRIPLE in shape_set or has_spo:
            zones.append(RoutingZone.PG_FACTS)

        # Degradation: if no signals beyond REDIS+PG_LOG, add QDRANT as fallback
        if len(zones) <= 2:
            zones.append(RoutingZone.QDRANT)

        return zones
