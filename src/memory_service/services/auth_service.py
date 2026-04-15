"""
内存认证服务

基于 JSON 文件的内存认证系统，支持：
- 用户注册/登录
- JWT access/refresh token
- API Key 管理
- 用户管理（角色/状态）
"""

import hashlib
import json
import logging
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from memory_service.core.security import (
    create_jwt,
    decode_jwt,
    hash_password,
    verify_password,
    generate_api_key,
)
from memory_service.core.exceptions import (
    AuthenticationError,
    NotFoundError,
    ValidationError,
)

logger = logging.getLogger(__name__)


class AuthUser:
    """认证用户"""

    def __init__(
        self,
        user_id: str,
        username: str,
        email: str,
        password_hash: str,
        roles: List[str],
        token_permission: str = "read_write",
        is_active: bool = True,
        created_at: Optional[str] = None,
        updated_at: Optional[str] = None,
        profile: Optional[Dict[str, Any]] = None,
    ):
        self.user_id = user_id
        self.username = username
        self.email = email
        self.password_hash = password_hash
        self.roles = roles
        self.token_permission = token_permission
        self.is_active = is_active
        self.created_at = created_at or datetime.now(timezone.utc).isoformat()
        self.updated_at = updated_at or datetime.now(timezone.utc).isoformat()
        self.profile = profile or {}

    def to_dict(self) -> Dict[str, Any]:
        return {
            "user_id": self.user_id,
            "username": self.username,
            "email": self.email,
            "password_hash": self.password_hash,
            "roles": self.roles,
            "token_permission": self.token_permission,
            "is_active": self.is_active,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "profile": self.profile,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AuthUser":
        return cls(**data)


class ApiKeyEntry:
    """API Key 条目"""

    def __init__(
        self,
        key_id: str,
        key_name: str,
        key_prefix: str,
        token_hash: str,
        user_id: str,
        token_permission: str = "read_write",
        created_at: Optional[str] = None,
        expires_at: Optional[str] = None,
        revoked_at: Optional[str] = None,
    ):
        self.key_id = key_id
        self.key_name = key_name
        self.key_prefix = key_prefix
        self.token_hash = token_hash
        self.user_id = user_id
        self.token_permission = token_permission
        self.created_at = created_at or datetime.now(timezone.utc).isoformat()
        self.expires_at = expires_at
        self.revoked_at = revoked_at

    def to_dict(self) -> Dict[str, Any]:
        return {
            "key_id": self.key_id,
            "key_name": self.key_name,
            "key_prefix": self.key_prefix,
            "token_hash": self.token_hash,
            "user_id": self.user_id,
            "token_permission": self.token_permission,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
            "revoked_at": self.revoked_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ApiKeyEntry":
        return cls(**data)


class RefreshTokenEntry:
    """Refresh Token 条目"""

    def __init__(
        self,
        token_id: str,
        token_hash: str,
        user_id: str,
        created_at: Optional[str] = None,
        expires_at: Optional[str] = None,
        revoked_at: Optional[str] = None,
    ):
        self.token_id = token_id
        self.token_hash = token_hash
        self.user_id = user_id
        self.created_at = created_at or datetime.now(timezone.utc).isoformat()
        self.expires_at = expires_at
        self.revoked_at = revoked_at

    def to_dict(self) -> Dict[str, Any]:
        return {
            "token_id": self.token_id,
            "token_hash": self.token_hash,
            "user_id": self.user_id,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
            "revoked_at": self.revoked_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RefreshTokenEntry":
        return cls(**data)


class AuthService:
    """
    内存认证服务

    使用 JSON 文件作为持久化存储，支持完整认证流程。
    """

    def __init__(
        self,
        jwt_secret: str = "dev-insecure-memory-service-secret",
        access_token_minutes: int = 60,
        refresh_token_minutes: int = 10080,
        store_path: Optional[str] = None,
    ):
        self._jwt_secret = jwt_secret
        self._access_token_minutes = access_token_minutes
        self._refresh_token_minutes = refresh_token_minutes
        self._store_path = store_path

        self._users: Dict[str, AuthUser] = {}
        self._api_keys: Dict[str, ApiKeyEntry] = {}
        self._refresh_tokens: Dict[str, RefreshTokenEntry] = {}
        self._request_log: List[Dict[str, Any]] = []

        if store_path and os.path.exists(store_path):
            self._load_store(store_path)

    def _load_store(self, path: str) -> None:
        """从 JSON 文件加载存储"""
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)

            for user_data in data.get("users", []):
                user = AuthUser.from_dict(user_data)
                self._users[user.user_id] = user

            for key_data in data.get("api_keys", []):
                key_entry = ApiKeyEntry.from_dict(key_data)
                self._api_keys[key_entry.key_id] = key_entry

            for rt_data in data.get("refresh_tokens", []):
                rt = RefreshTokenEntry.from_dict(rt_data)
                self._refresh_tokens[rt.token_id] = rt

            logger.info(f"Loaded auth store: {len(self._users)} users, {len(self._api_keys)} keys")

        except Exception as e:
            logger.error(f"Failed to load auth store from {path}: {e}")

    def save_store(self) -> None:
        """保存到 JSON 文件"""
        if not self._store_path:
            return

        data = {
            "users": [u.to_dict() for u in self._users.values()],
            "api_keys": [k.to_dict() for k in self._api_keys.values()],
            "refresh_tokens": [rt.to_dict() for rt in self._refresh_tokens.values()],
        }

        os.makedirs(os.path.dirname(self._store_path) or ".", exist_ok=True)
        with open(self._store_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    # ==================== 用户管理 ====================

    def register_user(
        self,
        username: str,
        email: str,
        password: str,
    ) -> AuthUser:
        """注册新用户"""
        # 检查用户名唯一性
        for user in self._users.values():
            if user.username == username:
                raise ValidationError(f"Username '{username}' already exists")
            if user.email == email:
                raise ValidationError(f"Email '{email}' already registered")

        user_id = f"user_{uuid.uuid4().hex[:16]}"
        pw_hash = hash_password(password)

        user = AuthUser(
            user_id=user_id,
            username=username,
            email=email,
            password_hash=pw_hash,
            roles=["user"],
            token_permission="read_write",
        )

        self._users[user_id] = user
        self.save_store()
        logger.info(f"Registered user: {username} ({user_id})")
        return user

    def authenticate_user(self, username: str, password: str) -> AuthUser:
        """认证用户"""
        user = None
        for u in self._users.values():
            if u.username == username:
                user = u
                break

        if user is None:
            raise AuthenticationError("Invalid username or password")

        if not user.is_active:
            raise AuthenticationError("User account is disabled")

        if not verify_password(password, user.password_hash):
            raise AuthenticationError("Invalid username or password")

        return user

    def get_user(self, user_id: str) -> AuthUser:
        """获取用户"""
        user = self._users.get(user_id)
        if user is None:
            raise NotFoundError(f"User {user_id}")
        return user

    def get_user_by_username(self, username: str) -> Optional[AuthUser]:
        """按用户名查找"""
        for u in self._users.values():
            if u.username == username:
                return u
        return None

    def list_users(self, skip: int = 0, limit: int = 10) -> tuple[list[AuthUser], int]:
        """列出用户"""
        all_users = sorted(self._users.values(), key=lambda u: u.created_at)
        total = len(all_users)
        return all_users[skip : skip + limit], total

    def update_user_roles(self, user_id: str, roles: List[str]) -> AuthUser:
        """更新用户角色"""
        user = self.get_user(user_id)
        user.roles = roles
        user.updated_at = datetime.now(timezone.utc).isoformat()
        self.save_store()
        return user

    def update_user_status(self, user_id: str, is_active: bool) -> AuthUser:
        """更新用户状态"""
        user = self.get_user(user_id)
        user.is_active = is_active
        user.updated_at = datetime.now(timezone.utc).isoformat()
        self.save_store()
        return user

    # ==================== Token 管理 ====================

    def create_tokens(self, user: AuthUser) -> Dict[str, Any]:
        """创建 access + refresh token 对"""
        now = datetime.now(timezone.utc)

        # Access token
        access_payload = {
            "sub": user.user_id,
            "username": user.username,
            "email": user.email,
            "roles": user.roles,
            "permission": user.token_permission,
            "type": "access",
        }
        access_token = create_jwt(
            access_payload,
            self._jwt_secret,
            expiration_minutes=self._access_token_minutes,
        )

        # Refresh token
        refresh_id = secrets.token_hex(12)
        refresh_raw = f"refresh_{refresh_id}_{secrets.token_hex(16)}"
        refresh_hash = hashlib.sha256(refresh_raw.encode()).hexdigest()
        refresh_expires = now + timedelta(minutes=self._refresh_token_minutes)

        rt_entry = RefreshTokenEntry(
            token_id=refresh_id,
            token_hash=refresh_hash,
            user_id=user.user_id,
            expires_at=refresh_expires.isoformat(),
        )
        self._refresh_tokens[refresh_id] = rt_entry

        # Create API key for the session
        api_key_raw = generate_api_key(prefix="sk")
        api_key_prefix = api_key_raw[:12]
        api_key_hash = hashlib.sha256(api_key_raw.encode()).hexdigest()

        api_key_entry = ApiKeyEntry(
            key_id=f"key_{uuid.uuid4().hex[:16]}",
            key_name=f"{user.username}-web-key",
            key_prefix=api_key_prefix,
            token_hash=api_key_hash,
            user_id=user.user_id,
        )
        self._api_keys[api_key_entry.key_id] = api_key_entry
        self.save_store()

        return {
            "access_token": access_token,
            "refresh_token": refresh_raw,
            "token_type": "bearer",
            "expires_in": self._access_token_minutes * 60,
            "user": {
                "user_id": user.user_id,
                "username": user.username,
                "email": user.email,
                "roles": user.roles,
                "token_permission": user.token_permission,
                "is_active": user.is_active,
                "created_at": user.created_at,
                "updated_at": user.updated_at,
            },
            "api_key": api_key_raw,
        }

    def refresh_access_token(self, refresh_token_raw: str) -> Dict[str, Any]:
        """用 refresh token 换新的 access token"""
        # 解析 refresh token
        parts = refresh_token_raw.split("_")
        if len(parts) < 2 or parts[0] != "refresh":
            raise AuthenticationError("Invalid refresh token format")

        refresh_id = parts[1]
        rt_entry = self._refresh_tokens.get(refresh_id)
        if rt_entry is None:
            raise AuthenticationError("Refresh token not found")

        # 验证 hash
        expected_hash = hashlib.sha256(refresh_token_raw.encode()).hexdigest()
        if rt_entry.token_hash != expected_hash:
            raise AuthenticationError("Invalid refresh token")

        # 检查过期和撤销
        if rt_entry.revoked_at:
            raise AuthenticationError("Refresh token has been revoked")

        if rt_entry.expires_at:
            expires = datetime.fromisoformat(rt_entry.expires_at)
            if datetime.now(timezone.utc) > expires:
                raise AuthenticationError("Refresh token has expired")

        # 获取用户
        user = self.get_user(rt_entry.user_id)
        if not user.is_active:
            raise AuthenticationError("User account is disabled")

        # 创建新 token 对
        return self.create_tokens(user)

    def validate_access_token(self, token: str) -> Dict[str, Any]:
        """验证 access token，返回 payload"""
        try:
            payload = decode_jwt(token, self._jwt_secret)
            if payload.get("type") != "access":
                raise AuthenticationError("Invalid token type")
            return payload
        except AuthenticationError:
            raise
        except Exception as e:
            # Check for expiration
            error_msg = str(e).lower()
            if "expired" in error_msg:
                raise AuthenticationError("Bearer token expired")
            raise AuthenticationError(f"Invalid token: {e}")

    # ==================== API Key 管理 ====================

    def create_api_key(
        self,
        user_id: str,
        key_name: str,
        token_permission: Optional[str] = None,
    ) -> Dict[str, Any]:
        """为用户创建 API Key"""
        user = self.get_user(user_id)

        api_key_raw = generate_api_key(prefix="sk")
        api_key_prefix = api_key_raw[:12]
        api_key_hash = hashlib.sha256(api_key_raw.encode()).hexdigest()

        key_id = f"key_{uuid.uuid4().hex[:16]}"

        entry = ApiKeyEntry(
            key_id=key_id,
            key_name=key_name,
            key_prefix=api_key_prefix,
            token_hash=api_key_hash,
            user_id=user_id,
            token_permission=token_permission or user.token_permission,
        )

        self._api_keys[key_id] = entry
        self.save_store()

        return {
            "key_id": key_id,
            "api_key": api_key_raw,
            "key_prefix": api_key_prefix,
            "token_permission": entry.token_permission,
        }

    # ==================== 请求日志（用于 Dashboard） ====================

    def log_request(self, request_record: Dict[str, Any]) -> None:
        """记录请求（用于仪表板统计）"""
        self._request_log.append(request_record)
        # 保持最近 10000 条
        if len(self._request_log) > 10000:
            self._request_log = self._request_log[-10000:]

    def get_request_log(self) -> List[Dict[str, Any]]:
        """获取请求日志"""
        return list(self._request_log)

    def get_dashboard_overview(self) -> Dict[str, Any]:
        """获取仪表板概览数据"""
        total = len(self._request_log)
        failed = sum(1 for r in self._request_log if not r.get("success", True))
        durations = [r.get("duration_ms", 0) for r in self._request_log if "duration_ms" in r]
        avg_duration = sum(durations) / len(durations) if durations else 0

        # 按 layer 统计读写
        read_layers: Dict[str, int] = {}
        write_targets: Dict[str, int] = {}
        for r in self._request_log:
            for layer, count in r.get("read_layers", {}).items():
                read_layers[layer] = read_layers.get(layer, 0) + count
            for target, count in r.get("write_targets", {}).items():
                write_targets[target] = write_targets.get(target, 0) + count

        # 最近错误
        recent_errors = [
            {
                "request_id": r.get("request_id", ""),
                "error_type": r.get("error_type", ""),
                "error_message": r.get("error_message", ""),
            }
            for r in reversed(self._request_log)
            if not r.get("success", True)
        ][:10]

        return {
            "overview": {
                "total_requests": total,
                "failed_requests": failed,
                "success_rate": (total - failed) / total if total > 0 else 1.0,
                "average_duration_ms": round(avg_duration, 2),
                "read_layers": read_layers,
                "write_targets": write_targets,
                "recent_errors": recent_errors,
            },
            "health": {},
            "metrics": {
                "total_requests": total,
                "total_errors": failed,
                "request_counts": {},
                "average_durations": {},
                "llm_calls": {},
            },
        }
