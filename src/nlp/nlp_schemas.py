"""
NLP Schemas - Pydantic models for NLP API request/response bodies.
"""

from __future__ import annotations

from typing import Optional, Any, Dict, List

from pydantic import BaseModel, Field


class NLPProcessRequest(BaseModel):
    text: str = Field(..., description="原始文本")
    mem_type: str = Field(
        default="knowledge", description="Memory type: parameter|event|preference|knowledge"
    )
    extract_relations: bool = Field(default=True, description="是否提取关系")


class NLPProcessResponse(BaseModel):
    success: bool = Field(default=True, description="是否成功")
    memcubes: List[Dict[str, Any]] = Field(default_factory=list, description="生成的 MemCube 列表")
    chunk_count: int = Field(default=0, description="分块数量")
    total_entities: int = Field(default=0, description="实体总数")
    total_keywords: int = Field(default=0, description="关键词总数")


class NLPQueryRequest(BaseModel):
    query: str = Field(..., description="用户查询字符串")


class NLPQueryResponse(BaseModel):
    success: bool = Field(default=True, description="是否成功")
    original: str = Field(..., description="原始查询")
    entities: List[str] = Field(default_factory=list, description="核心实体列表")
    actions: List[str] = Field(default_factory=list, description="动作列表")
    time_range: Optional[Dict[str, Any]] = Field(default=None, description="时间范围")
    rewritten: str = Field(..., description="扩展后的查询")
    filters: Dict[str, Any] = Field(default_factory=dict, description="多维过滤器")


class NLPChunkRequest(BaseModel):
    text: str = Field(..., description="待分块文本")
    chunk_size: int = Field(default=500, description="目标块大小", strict=True)
    chunk_overlap: int = Field(default=50, description="块重叠大小")
    min_chunk_size: int = Field(default=100, description="最小块大小")
    max_chunk_size: int = Field(default=1000, description="最大块大小")


class NLPChunkResponse(BaseModel):
    success: bool = Field(default=True, description="是否成功")
    chunks: List[Dict[str, Any]] = Field(default_factory=list, description="语义块列表")
    total_chunks: int = Field(default=0, description="总块数")


class NLPFilterRequest(BaseModel):
    entities: Optional[List[str]] = Field(default=None, description="实体列表")
    time_range: Optional[Dict[str, Any]] = Field(default=None, description="时间范围")
    keywords: Optional[List[str]] = Field(default=None, description="关键词列表")
    relation_types: Optional[List[str]] = Field(default=None, description="关系类型列表")


class NLPFilterResponse(BaseModel):
    success: bool = Field(default=True, description="是否成功")
    filters: Dict[str, Any] = Field(default_factory=dict, description="构建的过滤器")


class NLPStreamEvent(BaseModel):
    event: str = Field(..., description="事件类型: phase|entity|keyword|relation|result|error|ping")
    name: Optional[str] = Field(default=None, description="阶段名称")
    data: Optional[Dict[str, Any]] = Field(default=None, description="事件数据")
    text: Optional[str] = Field(default=None, description="文本内容")
    detail: Optional[str] = Field(default=None, description="错误详情")
