"""
API 依赖注入

FastAPI 依赖函数
"""

import logging
from typing import Optional

from fastapi import Depends, Header, HTTPException, status

from memory_service.core.permissions import AuthPrincipal, TokenValidator
from memory_service.core.config import Config
from memory_service.services.auth_service import AuthService


logger = logging.getLogger(__name__)


# ==================== 配置依赖 ====================

async def get_config() -> Config:
    """获取配置实例"""
    return Config.get_instance()


# ==================== 共享 AuthService 单例 ====================

_auth_service_instance: Optional[AuthService] = None


def get_auth_service() -> AuthService:
    """
    获取全局共享的 AuthService 单例。

    所有路由模块（auth/dashboard/admin）必须使用此依赖，
    确保用户数据和请求日志在同一个内存实例中共享。
    """
    global _auth_service_instance
    if _auth_service_instance is None:
        cfg = Config.get_instance()
        auth_cfg = cfg.auth
        _auth_service_instance = AuthService(
            jwt_secret=(auth_cfg.jwt_secret if auth_cfg else None) or "dev-insecure-memory-service-secret",
            access_token_minutes=(auth_cfg.access_token_minutes if auth_cfg else None) or 60,
            refresh_token_minutes=(auth_cfg.refresh_token_minutes if auth_cfg else None) or 10080,
            store_path=(auth_cfg.auth_store_path if auth_cfg else None),
        )
        logger.info("Shared AuthService singleton initialized")
    return _auth_service_instance


# ==================== 认证依赖 ====================

async def get_token_validator(config: Config = Depends(get_config)) -> TokenValidator:
    """获取Token验证器"""
    validator = TokenValidator()
    if hasattr(config, "auth") and config.auth:
        validator._jwt_secret = getattr(config.auth, "jwt_secret", "dev-insecure-secret")
    else:
        validator._jwt_secret = "dev-insecure-secret"
    return validator


async def get_current_principal(
    authorization: Optional[str] = Header(None),
    token_validator: TokenValidator = Depends(get_token_validator),
) -> AuthPrincipal:
    """
    获取当前认证主体

    从 Authorization header 中提取并验证token
    """
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authorization header",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        parts = authorization.strip().split(" ", 1)
        if len(parts) != 2:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authorization header format",
                headers={"WWW-Authenticate": "Bearer"},
            )
        scheme, token = parts[0], parts[1]
        if scheme.lower() != "bearer":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication scheme",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # 验证token
        principal = await token_validator.validate(token)
        return principal

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Token validation failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def require_permission(permission: str):
    """
    要求特定权限的依赖

    Usage:
        @app.get("/admin")
        async def admin_endpoint(
            principal: AuthPrincipal = Depends(require_permission("admin"))
        ):
            ...
    """
    async def permission_checker(
        principal: AuthPrincipal = Depends(get_current_principal),
    ) -> AuthPrincipal:
        if not principal.has_permission(permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: {permission} required",
            )
        return principal

    return permission_checker


# ==================== 可选依赖 ====================

async def get_optional_principal(
    authorization: Optional[str] = Header(None),
    token_validator: TokenValidator = Depends(get_token_validator),
) -> Optional[AuthPrincipal]:
    """
    获取可选的认证主体

    如果没有提供token，返回None而不是抛出异常
    """
    if not authorization:
        return None

    try:
        scheme, token = authorization.split()
        if scheme.lower() != "bearer":
            return None

        principal = await token_validator.validate(token)
        return principal

    except Exception:
        return None


__all__ = [
    "get_config",
    "get_token_validator",
    "get_current_principal",
    "require_permission",
    "get_optional_principal",
]
