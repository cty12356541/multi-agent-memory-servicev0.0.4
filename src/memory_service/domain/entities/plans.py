"""
执行计划实体

为请求解释器与编排器提供最小可用计划结构。
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from memory_service.core.constants import RecallLayer, RequestType


@dataclass
class RecallStep:
    layers: List[RecallLayer] = field(default_factory=list)
    top_k: int = 20
    time_window_hours: Optional[int] = None
    filters: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RecallStep":
        layers = [RecallLayer(layer) for layer in data.get("layers", [])]
        return cls(
            layers=layers,
            top_k=int(data.get("top_k", 20)),
            time_window_hours=data.get("time_window_hours"),
            filters=data.get("filters", {}) or {},
        )


@dataclass
class WriteStep:
    target_layer: str = "short_term"
    content: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "WriteStep":
        return cls(
            target_layer=str(data.get("target_layer", "short_term")),
            content=str(data.get("content", "")),
            metadata=data.get("metadata", {}) or {},
        )


@dataclass
class PromoteStep:
    source_layer: str = "mid_term"
    target_layer: str = "long_term_vector"
    condition: str = ""

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PromoteStep":
        return cls(
            source_layer=str(data.get("source_layer", "mid_term")),
            target_layer=str(data.get("target_layer", "long_term_vector")),
            condition=str(data.get("condition", "")),
        )


@dataclass
class ExecutionPlan:
    request_type: RequestType = RequestType.QUERY
    reasoning: str = ""
    recall_steps: List[RecallStep] = field(default_factory=list)
    write_steps: List[WriteStep] = field(default_factory=list)
    promote_steps: List[PromoteStep] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ExecutionPlan":
        request_type = RequestType(data.get("request_type", RequestType.QUERY.value))
        recall_steps = [RecallStep.from_dict(item) for item in data.get("recall_steps", [])]
        write_steps = [WriteStep.from_dict(item) for item in data.get("write_steps", [])]
        promote_steps = [PromoteStep.from_dict(item) for item in data.get("promote_steps", [])]
        return cls(
            request_type=request_type,
            reasoning=str(data.get("reasoning", "")),
            recall_steps=recall_steps,
            write_steps=write_steps,
            promote_steps=promote_steps,
        )
