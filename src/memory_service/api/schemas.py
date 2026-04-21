"""
API 数据模式定义

使用 Pydantic v2 进行请求/响应验证
"""

from typing import List, Dict, Any, Optional
from datetime import datetime
from pydantic import BaseModel, Field, field_validator
from enum import Enum


class RequestType(str, Enum):
    """请求类型"""
    READ = "read"
    WRITE = "write"
    COMPLEX = "complex"


class RecallLayer(str, Enum):
    """召回层级"""
    SHORT_TERM = "short_term"
    MID_TERM = "mid_term"
    LONG_TERM_VECTOR = "long_term_vector"
    LONG_TERM_RELATIONAL = "long_term_relational"
    LONG_TERM_GRAPH = "long_term_graph"


class MemoryType(str, Enum):
    """记忆类型"""
    EXPLICIT = "explicit"
    IMPLICIT = "implicit"
    PROCEDURAL = "procedural"
    SEMANTIC = "semantic"
    EPISODIC = "episodic"


# ==================== 请求模型 ====================

class MinimalMemoryRequest(BaseModel):
    """最小记忆请求"""
    query: str = Field(..., description="查询或写入内容", min_length=1)
    namespace: str = Field(..., description="命名空间 (tenant/workspace[/team])", min_length=1)
    agent_id: str = Field(..., description="代理ID", min_length=1)

    @field_validator('namespace')
    def validate_namespace(cls, v):
        if not v or v.strip() == "":
            raise ValueError('namespace cannot be empty')
        return v


class ExtendedMemoryRequest(MinimalMemoryRequest):
    """扩展记忆请求"""
    request_type: Optional[RequestType] = Field(None, description="请求类型(可选，自动推断)")
    context: Optional[Dict[str, Any]] = Field(None, description="请求上下文")
    layers: Optional[List[RecallLayer]] = Field(None, description="召回层级(仅读取有效)")
    limit: Optional[int] = Field(10, description="返回结果数量", ge=1, le=100)
    filters: Optional[Dict[str, Any]] = Field(None, description="过滤条件")


class MemoryWriteRequest(BaseModel):
    """记忆写入请求"""
    content: str = Field(..., description="要写入的内容", min_length=1)
    namespace: str = Field(..., description="命名空间")
    agent_id: str = Field(..., description="代理ID")
    mem_type: Optional[str] = Field(None, description="记忆类型(前端兼容)")
    memory_type: Optional[MemoryType] = Field(MemoryType.EXPLICIT, description="记忆类型")
    metadata: Optional[Dict[str, Any]] = Field(None, description="元数据")

    model_config = {"extra": "ignore"}


# ==================== 响应模型 ====================

class MemoryBlockSchema(BaseModel):
    """记忆块"""
    block_id: str
    content: str
    namespace: str
    agent_id: str
    layer: RecallLayer
    memory_type: Optional[MemoryType] = None
    metadata: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class MemoryResponse(BaseModel):
    """记忆响应"""
    success: bool
    content: str
    memories: List[MemoryBlockSchema] = []
    memory_count: int = 0
    trace_id: Optional[str] = None
    latency_ms: Optional[float] = None
    route: Optional[str] = None
    method: Optional[str] = None


class WriteResultSchema(BaseModel):
    """写入结果"""
    success: bool
    content: str
    block_id: Optional[str] = None
    trace_id: Optional[str] = None
    latency_ms: Optional[float] = None


# ==================== 认证相关 ====================

class UserRegistrationRequest(BaseModel):
    """用户注册请求"""
    username: str = Field(..., min_length=3, max_length=50)
    email: str = Field(..., pattern=r'^[^@]+@[^@]+\.[^@]+$')
    password: str = Field(..., min_length=8, max_length=100)
    full_name: Optional[str] = Field(None, max_length=100)


class UserLoginRequest(BaseModel):
    """用户登录请求"""
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class RefreshTokenRequest(BaseModel):
    """刷新Token请求"""
    refresh_token: str = Field(..., min_length=1)


class UserProfileSchema(BaseModel):
    """用户档案"""
    user_id: str
    username: str
    email: str
    full_name: Optional[str] = None
    role: str
    is_active: bool
    created_at: datetime
    updated_at: Optional[datetime] = None


class AuthTokensSchema(BaseModel):
    """认证Token"""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class AuthResponse(BaseModel):
    """认证响应"""
    tokens: AuthTokensSchema
    user: UserProfileSchema


# ==================== 健康检查 ====================

class HealthCheckResponse(BaseModel):
    """健康检查响应"""
    status: str
    version: str
    timestamp: datetime
    components: Dict[str, Any]


# ==================== 错误响应 ====================

class ErrorResponse(BaseModel):
    """错误响应"""
    error: str
    message: str
    detail: Optional[str] = None
    timestamp: datetime


# ==================== 仪表板 ====================

class DashboardOverview(BaseModel):
    """仪表板概览"""
    total_memories: int
    total_users: int
    total_requests: int
    avg_latency_ms: float
    fast_path_coverage: float


class RequestLogSchema(BaseModel):
    """请求日志"""
    trace_id: str
    request_type: str
    namespace: str
    agent_id: str
    latency_ms: float
    route: str
    success: bool
    timestamp: datetime


class MemoryActivitySchema(BaseModel):
    """记忆活动"""
    date: str
    writes: int
    reads: int
    promotes: int
