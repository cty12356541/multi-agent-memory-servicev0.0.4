"""
权限控制模块

提供：
- Token 权限验证
- 作用域检查
- 细粒度权限控制
"""

from typing import Any, Dict, List, Optional, Set
from dataclasses import dataclass, field
from enum import Enum

from .constants import TokenPermission, VisibilityScope
from .exceptions import PermissionDeniedError


@dataclass
class AuthPrincipal:
    """认证主体"""
    subject_id: str  # 用户 ID 或 API Key ID
    username: Optional[str] = None
    email: Optional[str] = None
    roles: Set[str] = field(default_factory=set)
    token_permission: TokenPermission = TokenPermission.READ
    auth_type: str = "token_key"  # jwt, api_key, token_key
    tenant_id: Optional[str] = None
    scopes: Set[str] = field(default_factory=set)
    
    @property
    def can_read(self) -> bool:
        """是否有读权限"""
        return self.token_permission in [
            TokenPermission.READ,
            TokenPermission.RW,
            TokenPermission.ADMIN,
        ]
    
    @property
    def can_write(self) -> bool:
        """是否有写权限"""
        return self.token_permission in [
            TokenPermission.WRITE,
            TokenPermission.RW,
            TokenPermission.ADMIN,
        ]
    
    @property
    def is_admin(self) -> bool:
        """是否是管理员"""
        return self.token_permission == TokenPermission.ADMIN or "admin" in self.roles

    def has_permission(self, permission: str) -> bool:
        """兼容路由层调用的权限判断。"""
        if self.is_admin:
            return True
        if permission.startswith("tk_read"):
            return self.can_read
        if permission.startswith("tk_write"):
            return self.can_write
        if permission == "memory:read":
            return self.can_read
        if permission == "memory:write":
            return self.can_write
        return False


class PermissionChecker:
    """
    权限检查器
    
    提供细粒度权限验证
    """
    
    def __init__(self):
        self._role_permissions: Dict[str, Set[str]] = {}
    
    def register_role_permissions(self, role: str, permissions: Set[str]) -> None:
        """注册角色权限"""
        self._role_permissions[role] = permissions
    
    def has_permission(self, principal: AuthPrincipal, permission: str) -> bool:
        """
        检查是否有权限
        
        Args:
            principal: 认证主体
            permission: 权限字符串，如 "memory:read", "memory:write", "admin:users"
        
        Returns:
            bool: 是否有权限
        """
        # 管理员拥有所有权限
        if principal.is_admin:
            return True
        
        # 检查 token 权限
        if permission == "memory:read" and not principal.can_read:
            return False
        if permission == "memory:write" and not principal.can_write:
            return False
        
        # 检查角色权限
        for role in principal.roles:
            if role in self._role_permissions:
                if permission in self._role_permissions[role]:
                    return True
        
        # 检查 scopes
        if permission in principal.scopes:
            return True
        
        return False
    
    def require_permission(self, principal: AuthPrincipal, permission: str) -> None:
        """
        要求有权限，否则抛出异常
        
        Raises:
            PermissionDeniedError: 如果没有权限
        """
        if not self.has_permission(principal, permission):
            raise PermissionDeniedError(
                f"Permission '{permission}' required",
                details={
                    "subject_id": principal.subject_id,
                    "required_permission": permission,
                    "current_permission": principal.token_permission.value,
                },
            )
    
    def check_scope_access(
        self,
        principal: AuthPrincipal,
        resource_scope: VisibilityScope,
        resource_team_id: Optional[str] = None,
        resource_creator_id: Optional[str] = None,
    ) -> bool:
        """
        检查作用域访问权限
        
        Args:
            principal: 认证主体
            resource_scope: 资源作用域
            resource_team_id: 资源所属团队 ID
            resource_creator_id: 资源创建者 ID（用于私有资源检查）
        
        Returns:
            bool: 是否可以访问
        """
        # 管理员拥有所有权限
        if principal.is_admin:
            return True
        
        if resource_scope == VisibilityScope.GLOBAL:
            return True
        
        if resource_scope == VisibilityScope.TEAM:
            if not resource_team_id:
                return False
            # 检查是否在同一个团队
            user_team_ids = getattr(principal, 'team_ids', set()) or set()
            if resource_team_id in user_team_ids:
                return True
            # 也允许 workspace 成员访问
            user_workspace_ids = getattr(principal, 'workspace_ids', set()) or set()
            return resource_team_id in user_workspace_ids
        
        if resource_scope == VisibilityScope.PRIVATE:
            # 私有资源只能被创建者访问
            if resource_creator_id and principal.subject_id == resource_creator_id:
                return True
            # 允许用户访问自己的私有资源
            if resource_creator_id is None:
                return True
            return False
        
        return False


class TokenValidator:
    """
    Token 验证器
    
    验证不同类型的 Token
    """
    
    def __init__(self):
        self._token_store: Optional[Any] = None
    
    def set_token_store(self, store: Any) -> None:
        """设置 Token 存储"""
        self._token_store = store

    async def validate(self, token: str) -> AuthPrincipal:
        """
        统一验证入口：
        - tk_*: token key
        - sk_*: api key
        - 其他: 当作 JWT
        """
        if token.startswith("tk_"):
            return await self.validate_token_key(token)
        if token.startswith("sk_"):
            return await self.validate_api_key(token)
        secret = getattr(self, "_jwt_secret", "dev-insecure-secret")
        return await self.validate_jwt(token, secret)
    
    async def validate_token_key(self, token_key: str) -> AuthPrincipal:
        """
        验证 Token Key
        
        Args:
            token_key: Token Key 字符串
        
        Returns:
            AuthPrincipal: 认证主体
        
        Raises:
            AuthenticationError: 如果 Token 无效
        """
        # TODO: 从存储中验证 Token
        # 这里是简化实现
        if token_key.startswith("tk_"):
            permission_str = token_key.replace("tk_", "")
            try:
                # 兼容 tk_read / tk_write / tk_rw / tk_admin 以及 read / write / rw / admin
                try:
                    permission = TokenPermission(token_key)
                except ValueError:
                    permission = TokenPermission(f"tk_{permission_str}")
                return AuthPrincipal(
                    subject_id=f"token_{token_key}",
                    token_permission=permission,
                    auth_type="token_key",
                )
            except ValueError:
                pass
        
        raise PermissionDeniedError(f"Invalid token key: {token_key}")
    
    async def validate_jwt(self, jwt_token: str, secret: str) -> AuthPrincipal:
        """
        验证 JWT Token
        
        Args:
            jwt_token: JWT Token 字符串
            secret: JWT 密钥
        
        Returns:
            AuthPrincipal: 认证主体
        
        Raises:
            AuthenticationError: 如果 Token 无效或过期
        """
        # TODO: 实现 JWT 验证
        from .security import decode_jwt
        
        try:
            payload = decode_jwt(jwt_token, secret)
            raw_permission = payload.get("permission", "tk_read")
            # 兼容 AuthService 里生成的 read_only/read_write/admin 等值
            permission_map = {
                "read": "tk_read",
                "read_only": "tk_read",
                "write": "tk_write",
                "read_write": "tk_rw",
                "rw": "tk_rw",
                "admin": "tk_admin",
            }
            normalized_permission = permission_map.get(str(raw_permission), str(raw_permission))
            return AuthPrincipal(
                subject_id=payload.get("sub", ""),
                username=payload.get("username"),
                email=payload.get("email"),
                roles=set(payload.get("roles", [])),
                token_permission=TokenPermission(normalized_permission),
                auth_type="jwt",
                tenant_id=payload.get("tenant_id"),
            )
        except Exception as e:
            raise PermissionDeniedError(f"Invalid JWT token: {str(e)}")
    
    async def validate_api_key(self, api_key: str) -> AuthPrincipal:
        """
        验证 API Key
        
        Args:
            api_key: API Key 字符串
        
        Returns:
            AuthPrincipal: 认证主体
        
        Raises:
            AuthenticationError: 如果 API Key 无效
        """
        if not self._token_store:
            raise ValueError("Token store not set")
        
        # TODO: 从存储中验证 API Key
        # 这里是简化实现
        if api_key.startswith("sk_"):
            return AuthPrincipal(
                subject_id=f"api_key_{api_key[:8]}",
                token_permission=TokenPermission.RW,
                auth_type="api_key",
            )
        
        raise PermissionDeniedError(f"Invalid API key: {api_key}")


# 全局权限检查器实例
_permission_checker = PermissionChecker()
_token_validator = TokenValidator()


def get_permission_checker() -> PermissionChecker:
    """获取全局权限检查器"""
    return _permission_checker


def get_token_validator() -> TokenValidator:
    """获取全局 Token 验证器"""
    return _token_validator
