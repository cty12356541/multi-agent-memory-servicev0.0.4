"""
API 错误处理

统一的异常处理和错误响应
"""

from typing import Dict, Any, Optional
from datetime import datetime
import logging

from fastapi import Request, status
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from memory_service.core.exceptions import (
    MemoryServiceError,
    BackendUnavailableError,
    ValidationError,
    AuthenticationError,
    PermissionError,
    NotFoundError,
)


logger = logging.getLogger(__name__)


class ErrorResponse:
    """错误响应格式"""

    def __init__(
        self,
        error: str,
        message: str,
        detail: Optional[str] = None,
        timestamp: Optional[datetime] = None,
    ):
        self.error = error
        self.message = message
        self.detail = detail
        self.timestamp = timestamp or datetime.now()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "error": self.error,
            "message": self.message,
            "detail": self.detail,
            "timestamp": self.timestamp.isoformat(),
        }


def map_exception_to_status(exc: Exception) -> int:
    """将异常映射到HTTP状态码"""
    if isinstance(exc, AuthenticationError):
        return status.HTTP_401_UNAUTHORIZED
    elif isinstance(exc, PermissionError):
        return status.HTTP_403_FORBIDDEN
    elif isinstance(exc, NotFoundError):
        return status.HTTP_404_NOT_FOUND
    elif isinstance(exc, ValidationError):
        return status.HTTP_400_BAD_REQUEST
    elif isinstance(exc, BackendUnavailableError):
        return status.HTTP_503_SERVICE_UNAVAILABLE
    elif isinstance(exc, MemoryServiceError):
        return status.HTTP_500_INTERNAL_SERVER_ERROR
    else:
        return status.HTTP_500_INTERNAL_SERVER_ERROR


async def memory_service_exception_handler(request: Request, exc: MemoryServiceError) -> JSONResponse:
    """处理 MemoryServiceError"""
    status_code = map_exception_to_status(exc)
    error_response = ErrorResponse(
        error=exc.__class__.__name__,
        message=str(exc),
        detail=getattr(exc, "detail", None),
    )

    logger.error(
        f"MemoryServiceError: {exc.__class__.__name__} - {exc}",
        extra={
            "path": request.url.path,
            "method": request.method,
            "status_code": status_code,
        },
    )

    return JSONResponse(
        status_code=status_code,
        content=error_response.to_dict(),
    )


async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """处理通用异常"""
    error_response = ErrorResponse(
        error="InternalServerError",
        message="An unexpected error occurred",
        detail=str(exc) if logger.isEnabledFor(logging.DEBUG) else None,
    )

    logger.exception(
        f"Unhandled exception: {exc.__class__.__name__}",
        extra={
            "path": request.url.path,
            "method": request.method,
        },
    )

    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=error_response.to_dict(),
    )


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """处理请求验证错误"""
    errors = []
    for error in exc.errors():
        errors.append({
            "field": ".".join(str(loc) for loc in error["loc"]),
            "message": error["msg"],
            "type": error["type"],
        })

    error_response = ErrorResponse(
        error="ValidationError",
        message="Request validation failed",
        detail=f"Invalid input: {', '.join(e['message'] for e in errors)}",
    )

    logger.warning(
        f"Validation error: {errors}",
        extra={
            "path": request.url.path,
            "method": request.method,
        },
    )

    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            **error_response.to_dict(),
            "errors": errors,
        },
    )


async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """处理HTTP异常"""
    error_response = ErrorResponse(
        error="HTTPError",
        message=exc.detail,
    )

    return JSONResponse(
        status_code=exc.status_code,
        content=error_response.to_dict(),
    )


def raise_http_exception(
    status_code: int,
    message: str,
    detail: Optional[str] = None,
) -> None:
    """抛出HTTP异常"""
    raise StarletteHTTPException(
        status_code=status_code,
        detail=message,
    )


__all__ = [
    "ErrorResponse",
    "map_exception_to_status",
    "memory_service_exception_handler",
    "generic_exception_handler",
    "validation_exception_handler",
    "http_exception_handler",
    "raise_http_exception",
]
