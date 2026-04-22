"""
NLP Schemas - Pydantic models for NLP API.

Request/Response models for:
- NLP text processing
- Query processing
- Semantic chunking
- Multi-dimensional filtering
"""

from __future__ import annotations

from typing import Optional, Any, Dict, List
from pydantic import BaseModel, Field


class MemCubeContentSchema(BaseModel):
    original_text: str = Field(default="", description="原始文本")
    entities: List[str] = Field(default_factory=list, description="实体列表")
    entity_types: Dict[str, str] = Field(default_factory=dict, description="实体类型映射")
    relations: List[str] = Field(default_factory=list, description="关系列表")
    temporal: Optional[str] = Field(default=None, description="时间信息")
    emotional: str = Field(default="neutral", description="情感倾向")
    keywords: List[str] = Field(default_factory=list, description="关键词列表")
    summary: Optional[str] = Field(default=None, description="摘要")


class MemCubeSchema(BaseModel):
    mem_id: str = Field(default="", description="MemCube ID")
    type: str = Field(default="knowledge", description="类型: parameter|event|preference|knowledge")
    access_policy: str = Field(default="public", description="访问策略")
    retention: str = Field(default="permanent", description="保留策略")
    sensitivity: str = Field(default="PII_L3", description="敏感度: PII_L1|L2|L3")
    content: MemCubeContentSchema = Field(default_factory=MemCubeContentSchema, description="内容")

    class Config:
        json_schema_extra = {
            "example": {
                "mem_id": "dx_20240101_abc123",
                "type": "knowledge",
                "access_policy": "public",
                "retention": "permanent",
                "sensitivity": "PII_L3",
                "content": {
                    "original_text": "用户张三喜欢辣的食物",
                    "entities": ["张三"],
                    "entity_types": {"张三": "PER"},
                    "relations": ["张三->喜欢->辣的食物"],
                    "temporal": None,
                    "emotional": "neutral",
                    "keywords": ["辣", "食物", "喜欢"],
                    "summary": None,
                },
            }
        }


class NLPProcessRequestSchema(BaseModel):
    text: str = Field(..., description="原始文本", min_length=1)
    mem_type: str = Field(
        default="knowledge", description="Memory type: parameter|event|preference|knowledge"
    )
    extract_relations: bool = Field(default=True, description="是否提取关系")


class NLPProcessResponseSchema(BaseModel):
    success: bool = Field(default=True, description="是否成功")
    memcubes: List[Dict[str, Any]] = Field(default_factory=list, description="生成的 MemCube 列表")
    chunk_count: int = Field(default=0, description="分块数量")
    total_entities: int = Field(default=0, description="实体总数")
    total_keywords: int = Field(default=0, description="关键词总数")


class NLPQueryRequestSchema(BaseModel):
    query: str = Field(..., description="用户查询字符串", min_length=1)


class NLPQueryResponseSchema(BaseModel):
    success: bool = Field(default=True, description="是否成功")
    original: str = Field(..., description="原始查询")
    entities: List[str] = Field(default_factory=list, description="核心实体列表")
    actions: List[str] = Field(default_factory=list, description="动作列表")
    time_range: Optional[Dict[str, Any]] = Field(default=None, description="时间范围")
    rewritten: str = Field(..., description="扩展后的查询")
    filters: Dict[str, Any] = Field(default_factory=dict, description="多维过滤器")


class NLPChunkRequestSchema(BaseModel):
    text: str = Field(..., description="待分块文本", min_length=1)
    chunk_size: int = Field(default=500, description="目标块大小", ge=100, le=2000, strict=True)
    chunk_overlap: int = Field(default=50, description="块重叠大小", ge=0, le=500)
    min_chunk_size: int = Field(default=100, description="最小块大小", ge=10, le=500)
    max_chunk_size: int = Field(default=1000, description="最大块大小", ge=100, le=5000)


class NLPChunkResponseSchema(BaseModel):
    success: bool = Field(default=True, description="是否成功")
    chunks: List[Dict[str, Any]] = Field(default_factory=list, description="语义块列表")
    total_chunks: int = Field(default=0, description="总块数")


class NLPFilterRequestSchema(BaseModel):
    entities: Optional[List[str]] = Field(default=None, description="实体列表")
    time_range: Optional[Dict[str, Any]] = Field(default=None, description="时间范围")
    keywords: Optional[List[str]] = Field(default=None, description="关键词列表")
    relation_types: Optional[List[str]] = Field(default=None, description="关系类型列表")


class NLPFilterResponseSchema(BaseModel):
    success: bool = Field(default=True, description="是否成功")
    filters: Dict[str, Any] = Field(default_factory=dict, description="构建的过滤器")


class NLPStreamPhaseEvent(BaseModel):
    event: str = Field(default="phase", description="事件类型")
    name: str = Field(..., description="阶段名称: chunking|processing|chunk_N|complete")
    data: Dict[str, Any] = Field(default_factory=dict, description="阶段数据")


class NLPStreamEntityEvent(BaseModel):
    event: str = Field(default="entity", description="事件类型")
    data: Dict[str, Any] = Field(..., description="实体数据: {entity, type}")


class NLPStreamKeywordEvent(BaseModel):
    event: str = Field(default="keyword", description="事件类型")
    data: Dict[str, Any] = Field(..., description="关键词数据: {keyword, score}")


class NLPStreamRelationEvent(BaseModel):
    event: str = Field(default="relation", description="事件类型")
    data: Dict[str, Any] = Field(..., description="关系数据: {subject, relation, object}")


class NLPStreamResultEvent(BaseModel):
    event: str = Field(default="result", description="事件类型")
    data: Dict[str, Any] = Field(..., description="结果数据")


class NLPStreamErrorEvent(BaseModel):
    event: str = Field(default="error", description="事件类型")
    detail: str = Field(..., description="错误详情")


class NLPStreamPingEvent(BaseModel):
    event: str = Field(default="ping", description="事件类型")
    ts: int = Field(default=0, description="时间戳")


class NLPStreamEvent(BaseModel):
    event: str = Field(..., description="事件类型: phase|entity|keyword|relation|result|error|ping")
    name: Optional[str] = Field(default=None, description="阶段名称")
    data: Optional[Dict[str, Any]] = Field(default=None, description="事件数据")
    text: Optional[str] = Field(default=None, description="文本内容")
    detail: Optional[str] = Field(default=None, description="错误详情")


class MemCubeRecallRequestSchema(BaseModel):
    query: str = Field(..., description="查询字符串")
    filters: Optional[Dict[str, Any]] = Field(default=None, description="过滤器")
    limit: int = Field(default=10, description="返回数量限制", ge=1, le=100)
    namespace: str = Field(default="default", description="命名空间")


class MemCubeRecallResponseSchema(BaseModel):
    success: bool = Field(default=True, description="是否成功")
    memcubes: List[Dict[str, Any]] = Field(default_factory=list, description="记忆列表")
    total: int = Field(default=0, description="总数")
    query: str = Field(default="", description="查询字符串")


class MemCubeStoreRequestSchema(BaseModel):
    memcube: Dict[str, Any] = Field(..., description="MemCube 数据")
    namespace: str = Field(default="default", description="命名空间")
    agent_id: str = Field(default="user", description="Agent ID")


class MemCubeStoreResponseSchema(BaseModel):
    success: bool = Field(default=True, description="是否成功")
    mem_id: str = Field(..., description="存储的 MemCube ID")


class NLPHealthResponseSchema(BaseModel):
    status: str = Field(..., description="状态: healthy|loading|error")
    model: str = Field(..., description="模型名称")
    loaded: bool = Field(..., description="是否已加载")
    features: Dict[str, bool] = Field(default_factory=dict, description="功能特性")


__all__ = [
    "MemCubeContentSchema",
    "MemCubeSchema",
    "NLPProcessRequestSchema",
    "NLPProcessResponseSchema",
    "NLPQueryRequestSchema",
    "NLPQueryResponseSchema",
    "NLPChunkRequestSchema",
    "NLPChunkResponseSchema",
    "NLPFilterRequestSchema",
    "NLPFilterResponseSchema",
    "NLPStreamEvent",
    "MemCubeRecallRequestSchema",
    "MemCubeRecallResponseSchema",
    "MemCubeStoreRequestSchema",
    "MemCubeStoreResponseSchema",
    "NLPHealthResponseSchema",
]
