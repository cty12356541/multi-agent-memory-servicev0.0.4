"""
MemCube - Structured memory data model.

MemCube Schema:
{
    "mem_id": "dx_2023_xxx",
    "type": "parameter|event|preference|knowledge",
    "access_policy": "string",
    "retention": "string",
    "sensitivity": "PII_L1|L2|L3",
    "content": {
        "original_text": "原始文本",
        "entities": ["实体1", "实体2"],
        "entity_types": {"实体1": "PER", ...},
        "relations": ["实体1->关系->实体2"],
        "temporal": "2023-05-15",
        "emotional": "neutral|positive|negative|frustrated",
        "keywords": ["关键词1", "关键词2"],
        "summary": "核心摘要（可选）"
    }
}
"""

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
import uuid
from datetime import datetime


class MemCubeType(str, Enum):
    """Memory type enum."""
    PARAMETER = "parameter"
    EVENT = "event"
    PREFERENCE = "preference"
    KNOWLEDGE = "knowledge"


class Sensitivity(str, Enum):
    """Data sensitivity level."""
    L1 = "PII_L1"  # High sensitivity (personal info)
    L2 = "PII_L2"  # Medium sensitivity
    L3 = "PII_L3"  # Low sensitivity


class EmotionalValence(str, Enum):
    """Emotional valence."""
    NEUTRAL = "neutral"
    POSITIVE = "positive"
    NEGATIVE = "negative"
    FRUSTRATED = "frustrated"


@dataclass
class MemCubeContent:
    """Content field of MemCube."""
    original_text: str = ""
    entities: list[str] = field(default_factory=list)
    entity_types: dict[str, str] = field(default_factory=dict)
    relations: list[str] = field(default_factory=list)
    temporal: Optional[str] = None
    emotional: str = "neutral"
    keywords: list[str] = field(default_factory=list)
    summary: Optional[str] = None
    semantic_roles: list[str] = field(default_factory=list)
    pos_tags: dict[str, str] = field(default_factory=dict)
    
    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "original_text": self.original_text,
            "entities": self.entities,
            "entity_types": self.entity_types,
            "relations": self.relations,
            "temporal": self.temporal,
            "emotional": self.emotional,
            "keywords": self.keywords,
            "summary": self.summary,
            "semantic_roles": self.semantic_roles,
            "pos_tags": self.pos_tags,
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "MemCubeContent":
        """Create from dictionary."""
        return cls(
            original_text=data.get("original_text", ""),
            entities=data.get("entities", []),
            entity_types=data.get("entity_types", {}),
            relations=data.get("relations", []),
            temporal=data.get("temporal"),
            emotional=data.get("emotional", "neutral"),
            keywords=data.get("keywords", []),
            summary=data.get("summary"),
            semantic_roles=data.get("semantic_roles", []),
            pos_tags=data.get("pos_tags", {}),
        )


@dataclass
class MemCubeSchema:
    """
    Structured memory cube.
    
    This is the core data structure for storing processed memories
    with full NLP annotations.
    """
    mem_id: str = field(default_factory=lambda: f"dx_{datetime.now().strftime('%Y%m%d')}_{uuid.uuid4().hex[:8]}")
    type: str = "knowledge"
    access_policy: str = "public"
    retention: str = "permanent"
    sensitivity: str = "PII_L3"
    content: MemCubeContent = field(default_factory=MemCubeContent)
    nlp_metadata: Optional[dict] = None
    
    def to_dict(self) -> dict:
        """Convert to dictionary for storage."""
        return {
            "mem_id": self.mem_id,
            "type": self.type,
            "access_policy": self.access_policy,
            "retention": self.retention,
            "sensitivity": self.sensitivity,
            "content": self.content.to_dict(),
            "nlp_metadata": self.nlp_metadata,
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "MemCubeSchema":
        """Create from dictionary."""
        content = MemCubeContent.from_dict(data.get("content", {}))
        return cls(
            mem_id=data.get("mem_id", ""),
            type=data.get("type", "knowledge"),
            access_policy=data.get("access_policy", "public"),
            retention=data.get("retention", "permanent"),
            sensitivity=data.get("sensitivity", "PII_L3"),
            content=content,
            nlp_metadata=data.get("nlp_metadata"),
        )
    
    def add_entity(self, entity: str, entity_type: str) -> None:
        """Add entity with type."""
        if entity not in self.content.entities:
            self.content.entities.append(entity)
            self.content.entity_types[entity] = entity_type
    
    def add_relation(self, subject: str, relation: str, obj: str) -> None:
        """Add relation triplet."""
        rel_str = f"{subject}->{relation}->{obj}"
        if rel_str not in self.content.relations:
            self.content.relations.append(rel_str)
    
    def add_keyword(self, keyword: str) -> None:
        """Add keyword."""
        if keyword not in self.content.keywords:
            self.content.keywords.append(keyword)


def classify_mem_type(text: str, entities: list = None, relations: list = None) -> str:
    _TIME_PATTERN = re.compile(r'\d{4}年|\d{1,2}月|\d{1,2}日|今天|昨天|上周|本月|去年|前天|今年')
    _EVENT_VERBS = re.compile(r'通过|参加了|举办|发布|上线|完成|发生')
    _PREFERENCE_WORDS = re.compile(r'喜欢|偏好|推荐|讨厌|希望|想要|不爱|最喜欢|最讨厌|倾向于|更倾向于')
    _PARAMETER_WORDS = re.compile(r'设置|参数|配置|阈值|超时|限制|上限|下限|大小|数量|端口|地址|密码|密钥|开启|关闭|启用|禁用')

    entity_types_set = set()
    if entities:
        for item in entities:
            if len(item) >= 2:
                entity_types_set.add(item[1])

    has_time = bool(_TIME_PATTERN.search(text))
    has_person_or_org = bool(entity_types_set & {'PERSON', 'ORGANIZATION'})
    has_event_verb = bool(_EVENT_VERBS.search(text))

    if has_time and has_person_or_org and has_event_verb:
        return MemCubeType.EVENT.value

    if _PREFERENCE_WORDS.search(text):
        return MemCubeType.PREFERENCE.value

    if _PARAMETER_WORDS.search(text):
        return MemCubeType.PARAMETER.value

    return MemCubeType.KNOWLEDGE.value


def assess_sensitivity(text: str, entities: list = None) -> str:
    _ID_CARD = re.compile(r'\d{17}[\dXx]')
    _PHONE = re.compile(r'1[3-9]\d{9}')
    _BANK_CARD = re.compile(r'\d{16,19}')
    _EMAIL = re.compile(r'[\w.-]+@[\w.-]+\.\w+')

    if _ID_CARD.search(text) or _PHONE.search(text) or _BANK_CARD.search(text) or _EMAIL.search(text):
        return Sensitivity.L1.value

    entity_types_set = set()
    if entities:
        for item in entities:
            if len(item) >= 2:
                entity_types_set.add(item[1])

    has_person = 'PERSON' in entity_types_set
    has_location = 'LOCATION' in entity_types_set
    has_org = 'ORGANIZATION' in entity_types_set

    if (has_person and has_location) or has_org:
        return Sensitivity.L2.value

    return Sensitivity.L3.value


def create_memcube(
    text: str,
    mem_type: str = "knowledge",
    entities: Optional[list[tuple[str, str]]] = None,
    relations: Optional[list[tuple[str, str, str]]] = None,
    keywords: Optional[list[str]] = None,
    temporal: Optional[str] = None,
    emotional: str = "neutral",
    sensitivity: Optional[str] = None,
) -> MemCubeSchema:
    """
    Factory function to create MemCube.
    
    Args:
        text: Original text
        mem_type: Memory type (pass None or "auto" for auto-classification)
        entities: List of (entity, type) tuples
        relations: List of (subject, relation, object) tuples
        keywords: List of keywords
        temporal: Time information
        emotional: Emotional valence
        sensitivity: Sensitivity level (pass None or "auto" for auto-assessment)
    
    Returns:
        MemCubeSchema instance
    """
    if mem_type is None or mem_type == "auto":
        mem_type = classify_mem_type(text, entities=entities, relations=relations)

    if sensitivity is None or sensitivity == "auto":
        sensitivity = assess_sensitivity(text, entities=entities)
    else:
        sensitivity = sensitivity

    content = MemCubeContent(
        original_text=text,
        temporal=temporal,
        emotional=emotional,
    )
    
    if entities:
        for item in entities:
            entity = item[0]
            etype = item[1]
            content.entities.append(entity)
            content.entity_types[entity] = etype
    
    if relations:
        for item in relations:
            subj, rel, obj = item[0], item[1], item[2]
            content.relations.append(f"{subj}->{rel}->{obj}")
    
    if keywords:
        content.keywords = keywords
    
    return MemCubeSchema(
        type=mem_type,
        sensitivity=sensitivity,
        content=content,
    )