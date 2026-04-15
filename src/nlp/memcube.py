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
    
    def to_dict(self) -> dict:
        """Convert to dictionary for storage."""
        return {
            "mem_id": self.mem_id,
            "type": self.type,
            "access_policy": self.access_policy,
            "retention": self.retention,
            "sensitivity": self.sensitivity,
            "content": self.content.to_dict(),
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


def create_memcube(
    text: str,
    mem_type: str = "knowledge",
    entities: Optional[list[tuple[str, str]]] = None,
    relations: Optional[list[tuple[str, str, str]]] = None,
    keywords: Optional[list[str]] = None,
    temporal: Optional[str] = None,
    emotional: str = "neutral",
) -> MemCubeSchema:
    """
    Factory function to create MemCube.
    
    Args:
        text: Original text
        mem_type: Memory type
        entities: List of (entity, type) tuples
        relations: List of (subject, relation, object) tuples
        keywords: List of keywords
        temporal: Time information
        emotional: Emotional valence
    
    Returns:
        MemCubeSchema instance
    """
    content = MemCubeContent(
        original_text=text,
        temporal=temporal,
        emotional=emotional,
    )
    
    # Add entities
    if entities:
        for entity, etype in entities:
            content.entities.append(entity)
            content.entity_types[entity] = etype
    
    # Add relations
    if relations:
        for subj, rel, obj in relations:
            content.relations.append(f"{subj}->{rel}->{obj}")
    
    # Add keywords
    if keywords:
        content.keywords = keywords
    
    return MemCubeSchema(
        type=mem_type,
        content=content,
    )