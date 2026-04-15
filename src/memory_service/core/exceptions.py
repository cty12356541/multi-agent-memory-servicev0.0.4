"""
异常定义模块
"""

from typing import Any, Dict, List, Optional


class MemoryServiceError(Exception):
    """记忆服务基础异常"""
    
    def __init__(
        self,
        message: str,
        details: Optional[Dict[str, Any]] = None,
        code: str = "MEMORY_SERVICE_ERROR",
    ):
        self.message = message
        self.details = details or {}
        self.code = code
        super().__init__(self.message)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "error": self.code,
            "message": self.message,
            "details": self.details,
        }


class ConfigurationError(MemoryServiceError):
    """配置错误"""
    
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(message, details, code="CONFIGURATION_ERROR")


class PermissionDeniedError(MemoryServiceError):
    """权限拒绝"""
    
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(message, details, code="PERMISSION_DENIED")


class PermissionError(PermissionDeniedError):
    """
    兼容旧代码的权限异常别名。
    """


class AuthenticationError(MemoryServiceError):
    """认证失败"""
    
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(message, details, code="AUTHENTICATION_ERROR")


class TokenExpiredError(AuthenticationError):
    """Token 过期"""
    
    def __init__(self, message: str = "Token expired", details: Optional[Dict[str, Any]] = None):
        super().__init__(message, details)


class NotFoundError(MemoryServiceError):
    """资源未找到"""
    
    def __init__(self, resource: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            f"{resource} not found",
            details,
            code="NOT_FOUND",
        )


class ValidationError(MemoryServiceError):
    """验证错误"""
    
    def __init__(
        self,
        message: str,
        field: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        d = details or {}
        if field:
            d["field"] = field
        super().__init__(message, d, code="VALIDATION_ERROR")


class StorageError(MemoryServiceError):
    """存储层错误"""
    
    def __init__(
        self,
        message: str,
        storage_type: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        d = details or {}
        if storage_type:
            d["storage_type"] = storage_type
        super().__init__(message, d, code="STORAGE_ERROR")


class RecallError(MemoryServiceError):
    """召回错误"""
    
    def __init__(
        self,
        message: str,
        layer: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        d = details or {}
        if layer:
            d["layer"] = layer
        super().__init__(message, d, code="RECALL_ERROR")


class LLMError(MemoryServiceError):
    """LLM 调用错误"""
    
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(message, details, code="LLM_ERROR")


class TimeoutError(MemoryServiceError):
    """超时错误"""
    
    def __init__(self, message: str, operation: Optional[str] = None, details: Optional[Dict[str, Any]] = None):
        d = details or {}
        if operation:
            d["operation"] = operation
        super().__init__(message, d, code="TIMEOUT_ERROR")


class RateLimitError(MemoryServiceError):
    """速率限制错误"""
    
    def __init__(self, message: str = "Rate limit exceeded", details: Optional[Dict[str, Any]] = None):
        super().__init__(message, details, code="RATE_LIMIT_EXCEEDED")


class FastPathError(MemoryServiceError):
    """极速通道错误"""
    
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(message, details, code="FAST_PATH_ERROR")


class BackendUnavailableError(MemoryServiceError):
    """后端服务不可用（网络/模型/数据库等依赖异常）"""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(message, details, code="BACKEND_UNAVAILABLE")
