"""
领域实体

核心数据模型和值对象
"""

from memory_service.domain.entities.memory import (
    MemoryBlock,
    ShortTermMemory,
    MidTermLogEvent,
    LongTermVectorMemory,
    LongTermRelationalMemory,
    LongTermGraphMemory,
    WriteResult,
    MemorySource,
    create_memory_block,
)
from memory_service.domain.entities.request_context import (
    RequestContext,
    AgentInfo,
    WorkspaceInfo,
)
from memory_service.domain.entities.plans import (
    ExecutionPlan,
    RecallStep,
    WriteStep,
    PromoteStep,
)

# 导出 orchestrator 引用但尚未独立定义的类型
# 这些类型在后续 D 阶段会移至独立的领域模块
from memory_service.core.constants import MemoryType, RecallLayer, RequestType, VisibilityScope

__all__ = [
    # Memory entities
    "MemoryBlock",
    "ShortTermMemory",
    "MidTermLogEvent",
    "LongTermVectorMemory",
    "LongTermRelationalMemory",
    "LongTermGraphMemory",
    "WriteResult",
    "MemorySource",
    "create_memory_block",
    # Request context
    "RequestContext",
    "AgentInfo",
    "WorkspaceInfo",
    # Plan entities
    "ExecutionPlan",
    "RecallStep",
    "WriteStep",
    "PromoteStep",
    # Re-exported constants (used by orchestrator)
    "MemoryType",
    "RecallLayer",
    "RequestType",
    "VisibilityScope",
]
