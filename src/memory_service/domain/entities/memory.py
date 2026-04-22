"""
领域实体 - 记忆对象

定义核心数据模型：
- MemoryBlock: 召回结果块
- WriteResult: 写入结果
- 各种记忆类型（短期、中期、长期）
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional
from enum import Enum

from memory_service.core.constants import MemoryType, VisibilityScope, PromotionStatus


class MemorySource(str, Enum):
    """记忆来源"""

    USER_INPUT = "user_input"
    AGENT_BEHAVIOR = "agent_behavior"
    LLM_GENERATED = "llm_generated"
    PROMOTED = "promoted"
    IMPORTED = "imported"


@dataclass
class MemoryBlock:
    """
    记忆块 - 召回结果的基本单元

    属性：
    - rank: 排名
    - memory_type: 记忆类型
    - title: 标题
    - content: 内容
    - reason: 召回原因
    - source_refs: 来源引用
    - confidence: 置信度 (0-1)
    - created_at: 创建时间
    - namespace: 命名空间
    - metadata: 元数据
    """

    rank: int
    memory_type: MemoryType
    title: str
    content: str
    reason: str
    source_refs: List[str] = field(default_factory=list)
    confidence: float = 0.8
    created_at: Optional[datetime] = None
    namespace: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MemoryBlock":
        if isinstance(data.get("memory_type"), str):
            data["memory_type"] = MemoryType(data["memory_type"])
        if isinstance(data.get("created_at"), str):
            data["created_at"] = datetime.fromisoformat(data["created_at"])
        data.setdefault("source_refs", [])
        data.setdefault("confidence", 0.8)
        data.setdefault("namespace", "")
        data.setdefault("metadata", {})
        return cls(
            **{
                k: v
                for k, v in data.items()
                if k
                in (
                    "rank",
                    "memory_type",
                    "title",
                    "content",
                    "reason",
                    "source_refs",
                    "confidence",
                    "created_at",
                    "namespace",
                    "metadata",
                )
            }
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "rank": self.rank,
            "memory_type": self.memory_type.value,
            "title": self.title,
            "content": self.content,
            "reason": self.reason,
            "source_refs": self.source_refs,
            "confidence": self.confidence,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "namespace": self.namespace,
            "metadata": self.metadata,
        }

    def truncate(self, max_length: int = 1000) -> "MemoryBlock":
        """截断内容"""
        if len(self.content) > max_length:
            content = self.content[:max_length] + "..."
        else:
            content = self.content

        return MemoryBlock(
            rank=self.rank,
            memory_type=self.memory_type,
            title=self.title,
            content=content,
            reason=self.reason,
            source_refs=self.source_refs,
            confidence=self.confidence,
            created_at=self.created_at,
            namespace=self.namespace,
            metadata=self.metadata,
        )


@dataclass
class ShortTermMemory(MemoryBlock):
    """短期记忆"""

    ttl_seconds: int = 3600

    def to_dict(self) -> Dict[str, Any]:
        d = super().to_dict()
        d["ttl_seconds"] = self.ttl_seconds
        return d


@dataclass
class MidTermLogEvent(MemoryBlock):
    """中期日志事件"""

    event_type: str = "goal_received"
    importance_score: float = 0.7
    visibility_scope: VisibilityScope = VisibilityScope.PRIVATE
    structured_payload: Dict[str, Any] = field(default_factory=dict)
    caused_by: Optional[str] = None
    source: MemorySource = MemorySource.AGENT_BEHAVIOR
    promotion_status: PromotionStatus = PromotionStatus.NOT_PROMOTED
    promoted_at: Optional[datetime] = None
    evidence_links: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        d = super().to_dict()
        d.update(
            {
                "event_type": self.event_type,
                "importance_score": self.importance_score,
                "visibility_scope": self.visibility_scope.value,
                "structured_payload": self.structured_payload,
                "caused_by": self.caused_by,
                "source": self.source.value,
                "promotion_status": self.promotion_status.value,
                "promoted_at": self.promoted_at.isoformat() if self.promoted_at else None,
                "evidence_links": self.evidence_links,
            }
        )
        return d


@dataclass
class LongTermVectorMemory(MemoryBlock):
    """长期向量记忆"""

    embedding: List[float] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)
    vector_dimension: int = 1024

    def to_dict(self) -> Dict[str, Any]:
        d = super().to_dict()
        d.update(
            {
                "tags": self.tags,
                "vector_dimension": self.vector_dimension,
            }
        )
        # 不包含原始 embedding（太大）
        return d


@dataclass
class LongTermRelationalMemory(MemoryBlock):
    """长期关系记忆（EAV 三元组）"""

    entity_id: str = ""
    attribute: str = ""
    value: Any = ""
    version: int = 1
    valid_from: Optional[datetime] = None
    valid_to: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        d = super().to_dict()
        d.update(
            {
                "entity_id": self.entity_id,
                "attribute": self.attribute,
                "value": str(self.value)[:200],
                "version": self.version,
                "valid_from": self.valid_from.isoformat() if self.valid_from else None,
                "valid_to": self.valid_to.isoformat() if self.valid_to else None,
            }
        )
        return d


@dataclass
class LongTermGraphMemory(MemoryBlock):
    """长期图谱记忆"""

    entity_type: str = "CONCEPT"
    entity_id: str = ""
    relations: List[Dict[str, Any]] = field(default_factory=list)
    properties: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        d = super().to_dict()
        d.update(
            {
                "entity_type": self.entity_type,
                "entity_id": self.entity_id,
                "relations": self.relations[:5],  # 只返回前 5 个关系
                "properties": self.properties,
            }
        )
        return d


@dataclass
class WriteResult:
    """
    写入结果

    属性：
    - target: 目标层
    - status: 状态 (written, failed, skipped)
    - summary: 摘要
    - count: 写入数量
    - metadata: 元数据
    """

    target: str
    status: str  # written, failed, skipped
    summary: str
    count: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "target": self.target,
            "status": self.status,
            "summary": self.summary,
            "count": self.count,
            "metadata": self.metadata,
        }

    @property
    def is_successful(self) -> bool:
        """是否成功"""
        return self.status == "written"

    @property
    def is_failed(self) -> bool:
        """是否失败"""
        return self.status == "failed"

    @property
    def is_skipped(self) -> bool:
        """是否跳过"""
        return self.status == "skipped"


# 工厂函数
def create_memory_block(
    memory_type: MemoryType,
    content: str,
    title: str = "",
    confidence: float = 0.8,
    **kwargs,
) -> MemoryBlock:
    """
    创建记忆块

    Args:
        memory_type: 记忆类型
        content: 内容
        title: 标题
        confidence: 置信度
        **kwargs: 其他参数

    Returns:
        MemoryBlock: 记忆块对象
    """
    common_params = {
        "rank": 0,
        "memory_type": memory_type,
        "title": title or content[:100],
        "content": content,
        "reason": "",
        "confidence": confidence,
        "created_at": datetime.utcnow(),
        "metadata": kwargs,
    }

    if memory_type == MemoryType.SHORT_TERM:
        return ShortTermMemory(**common_params, ttl_seconds=kwargs.get("ttl_seconds", 3600))
    elif memory_type == MemoryType.MID_TERM_LOG:
        return MidTermLogEvent(**common_params, **kwargs)
    elif memory_type == MemoryType.LONG_TERM_VECTOR:
        return LongTermVectorMemory(**common_params, **kwargs)
    elif memory_type == MemoryType.LONG_TERM_RELATIONAL:
        return LongTermRelationalMemory(**common_params, **kwargs)
    elif memory_type == MemoryType.LONG_TERM_GRAPH:
        return LongTermGraphMemory(**common_params, **kwargs)
    else:
        return MemoryBlock(**common_params)


@dataclass
class Memory:
    """
    Memory entity for write operations.

    This dataclass provides the structure expected by WriteRouter.create_memory()
    and related write operations.

    Attributes:
        id: Unique identifier for the memory
        key: Key for the memory
        value: Value/content of the memory
        memory_type: Type of memory (e.g., "fact", "conversation")
        tier: Storage tier (e.g., "short", "mid", "long")
        status: Status of the memory (e.g., "active", "archived")
        namespace: Namespace dictionary (tenant/workspace/agent info)
        metadata: Additional metadata
        created_at: Creation timestamp
        updated_at: Last update timestamp
    """

    id: str
    key: str
    value: Any
    memory_type: str = "fact"
    tier: str = "mid"
    status: str = "active"
    namespace: Dict[str, str] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert Memory to dictionary representation."""
        return {
            "id": self.id,
            "key": self.key,
            "value": self.value,
            "memory_type": self.memory_type,
            "tier": self.tier,
            "status": self.status,
            "namespace": self.namespace,
            "metadata": self.metadata,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
