"""
系统常量定义
"""

from enum import Enum, StrEnum


class TokenPermission(str, Enum):
    """Token 权限级别"""
    READ = "tk_read"
    WRITE = "tk_write"
    RW = "tk_rw"
    ADMIN = "tk_admin"


class MemoryType(str, Enum):
    """记忆类型"""
    # 兼容旧接口语义
    EXPLICIT = "short_term"
    IMPLICIT = "mid_term_log"
    PROCEDURAL = "long_term_relational"
    SEMANTIC = "long_term_vector"
    EPISODIC = "long_term_graph"
    SHORT_TERM = "short_term"
    MID_TERM_LOG = "mid_term_log"
    LONG_TERM_VECTOR = "long_term_vector"
    LONG_TERM_RELATIONAL = "long_term_relational"
    LONG_TERM_GRAPH = "long_term_graph"


class RecallLayer(str, Enum):
    """召回层"""
    SHORT_TERM = "short_term"
    MID_TERM = "mid_term"
    LONG_TERM_VECTOR = "long_term_vector"
    LONG_TERM_RELATIONAL = "long_term_relational"
    LONG_TERM_GRAPH = "long_term_graph"


class RequestType(str, Enum):
    """请求类型"""
    # 兼容旧代码中的 READ 语义（等同于 query）
    READ = "query"
    QUERY = "query"
    WRITE = "write"
    MIXED = "mixed"
    PROMOTE = "promote"


class VisibilityScope(str, Enum):
    """可见性范围"""
    PRIVATE = "private"
    TEAM = "team"
    GLOBAL = "global"


class PromotionStatus(str, Enum):
    """提升状态"""
    NOT_PROMOTED = "not_promoted"
    PROMOTED = "promoted"
    PARTIAL_PROMOTED = "partial_promoted"
    FAILED = "failed"


class ResponseMode(str, Enum):
    """响应模式"""
    AGENT_FRIENDLY = "agent_friendly"
    HUMAN_READABLE = "human_readable"
    RAW_JSON = "raw_json"
    VERBOSE = "verbose"


class DegradationType(str, Enum):
    """降级类型"""
    REDIS_UNAVAILABLE = "redis_unavailable"
    POSTGRES_UNAVAILABLE = "postgres_unavailable"
    QDRANT_UNAVAILABLE = "qdrant_unavailable"
    NEO4J_UNAVAILABLE = "neo4j_unavailable"
    LLM_FAILED = "llm_failed"
    RERANKER_FAILED = "reranker_failed"
    EMBEDDING_FAILED = "embedding_failed"
    PARTIAL_RECALL = "partial_recall"
    FAST_PATH_FAILED = "fast_path_failed"


class EventType(str, Enum):
    """事件类型"""
    GOAL_RECEIVED = "goal_received"
    ACTION_STARTED = "action_started"
    ACTION_COMPLETED = "action_completed"
    MEMORY_WRITTEN = "memory_written"
    MEMORY_PROMOTED = "memory_promoted"
    ERROR_OCCURRED = "error_occurred"


class AuthType(str, Enum):
    """认证类型"""
    JWT = "jwt"
    API_KEY = "api_key"
    TOKEN_KEY = "token_key"


# 默认配置值
DEFAULTS = {
    # 召回
    "RECALL_TOP_K": 20,
    "RECALL_TIME_WINDOW_HOURS": 24,
    "RECALL_MIN_CONFIDENCE": 0.8,
    # 重排
    "RERANK_TOP_K": 20,
    "RERANK_ENABLED": True,
    "RERANK_MIN_BLOCKS": 3,
    # 提升
    "MIN_IMPORTANCE_FOR_PROMOTION": 0.65,
    "AUTO_PROMOTE": True,
    # 极速通道
    "FAST_PATH_ENABLED": True,
    "FAST_PATH_MAX_LENGTH": 20,
    "FAST_PATH_MIN_CONFIDENCE": 0.9,
    "FAST_PATH_CACHE_TTL": 300,  # 5 分钟
    # 并发控制
    "MAX_CONCURRENT_LLM_CALLS": 10,
    "MAX_CONCURRENT_DB_QUERIES": 50,
    "MAX_CONCURRENT_REQUESTS": 100,
    # 超时
    "REQUEST_TIMEOUT_SECONDS": 120.0,
    "LLM_TIMEOUT_SECONDS": 30.0,
    "RECALL_TIMEOUT_SECONDS": 10.0,
}
