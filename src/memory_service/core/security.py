"""
安全模块

提供：
- 密码哈希和验证
- JWT 生成和验证
- 时间戳工具
- 敏感信息脱敏
"""

import hashlib
import html
import secrets
import jwt
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, List
import re


def sanitize_html(text: str) -> str:
    """
    转义 HTML 特殊字符，防止 XSS 注入

    转义字符： < > & " '

    Args:
        text: 原始文本

    Returns:
        str: 转义后的安全文本
    """
    return html.escape(text, quote=True)


def hash_password(password: str, salt: Optional[str] = None) -> str:
    """
    哈希密码

    Args:
        password: 明文密码
        salt: 盐值，如果为 None 则随机生成

    Returns:
        str: 哈希后的密码 (格式: salt$hash)
    """
    if salt is None:
        salt = secrets.token_hex(16)

    # 使用 PBKDF2 进行哈希
    pwd_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        100000,  # 迭代次数
    ).hex()

    return f"{salt}${pwd_hash}"


def verify_password(password: str, hashed_password: str) -> bool:
    """
    验证密码

    Args:
        password: 明文密码
        hashed_password: 哈希后的密码

    Returns:
        bool: 是否匹配
    """
    try:
        salt, pwd_hash = hashed_password.split("$", 1)
        new_hash = hash_password(password, salt)
        return secrets.compare_digest(new_hash, hashed_password)
    except ValueError:
        return False


def create_jwt(
    payload: Dict[str, Any],
    secret: str,
    expiration_minutes: int = 60,
    algorithm: str = "HS256",
) -> str:
    """
    生成 JWT Token

    Args:
        payload: Token 载荷
        secret: 密钥
        expiration_minutes: 过期时间（分钟）
        algorithm: 加密算法

    Returns:
        str: JWT Token
    """
    exp = datetime.now(timezone.utc) + timedelta(minutes=expiration_minutes)

    token_payload = {
        **payload,
        "exp": exp,
        "iat": datetime.now(timezone.utc),
    }

    return jwt.encode(token_payload, secret, algorithm=algorithm)


def decode_jwt(
    token: str,
    secret: str,
    algorithms: List[str] = None,
) -> Dict[str, Any]:
    """
    解码 JWT Token

    Args:
        token: JWT Token
        secret: 密钥
        algorithms: 允许的算法列表

    Returns:
        Dict: Token 载荷

    Raises:
        jwt.InvalidTokenError: Token 无效或过期
    """
    if algorithms is None:
        algorithms = ["HS256"]

    return jwt.decode(token, secret, algorithms=algorithms)


def utc_now() -> datetime:
    """获取当前 UTC 时间"""
    return datetime.now(timezone.utc)


def timestamp_to_datetime(ts: float) -> datetime:
    """时间戳转 datetime"""
    return datetime.fromtimestamp(ts, tz=timezone.utc)


def datetime_to_timestamp(dt: datetime) -> float:
    """datetime 转时间戳"""
    return dt.timestamp()


def generate_api_key(prefix: str = "sk") -> str:
    """
    生成 API Key

    Args:
        prefix: 前缀

    Returns:
        str: API Key
    """
    random_bytes = secrets.token_bytes(16)
    key = random_bytes.hex()
    return f"{prefix}_{key}"


def generate_token_key(permission: str = "rw") -> str:
    """
    生成 Token Key

    Args:
        permission: 权限 (read/write/rw)

    Returns:
        str: Token Key
    """
    random_bytes = secrets.token_bytes(8)
    key = random_bytes.hex()
    return f"tk_{permission}_{key}"


class SensitiveDataRedactor:
    """
    敏感信息脱敏器

    脱敏类型：
    - 邮箱地址
    - 手机号
    - 身份证号
    - IP 地址
    - 密码
    - API Key
    - JWT Token
    """

    # 正则表达式模式
    PATTERNS = {
        "email": (
            r"([a-zA-Z0-9._%+-]+)@([a-zA-Z0-9.-]+\.[a-zA-Z]{2,})",
            r"\1***\2",
        ),
        "phone": (
            r"(\d{3})\d{4}(\d{4})",
            r"\1****\2",
        ),
        "id_card": (
            r"(\d{6})\d{8}(\d{4})",
            r"\1********\2",
        ),
        "ip": (
            r"(\d+\.\d+)\.\d+\.\d+",
            r"\1.***.***",
        ),
        "api_key": (
            r"(sk_|pk_|tk_)[A-Za-z0-9]{4,}[A-Za-z0-9]*",
            r"\1****",
        ),
        "jwt": (
            r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+",
            r"eyJ***.***.***",
        ),
        "password": (
            r'["\']?[pP]assword["\']?\s*[:=]\s*["\']?[^"\']+\s*["\']?',
            r"***",
        ),
    }

    def redact(self, text: str, types: Optional[List[str]] = None) -> str:
        """
        脱敏文本

        Args:
            text: 原始文本
            types: 要脱敏的类型列表，如果为 None 则脱敏所有类型

        Returns:
            str: 脱敏后的文本
        """
        if types is None:
            types = list(self.PATTERNS.keys())

        result = text
        for data_type in types:
            if data_type in self.PATTERNS:
                pattern, replacement = self.PATTERNS[data_type]
                result = re.sub(pattern, replacement, result)

        return result

    def redact_dict(
        self, data: Dict[str, Any], types: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        脱敏字典

        Args:
            data: 原始字典
            types: 要脱敏的类型列表

        Returns:
            Dict: 脱敏后的字典
        """
        redacted = {}
        for key, value in data.items():
            if isinstance(value, str):
                # 检查字段名，如果是敏感字段则脱敏
                if any(
                    sensitive in key.lower() for sensitive in ["password", "token", "secret", "key"]
                ):
                    redacted[key] = "***"
                else:
                    redacted[key] = self.redact(value, types)
            elif isinstance(value, dict):
                redacted[key] = self.redact_dict(value, types)
            elif isinstance(value, list):
                redacted[key] = [
                    self.redact_dict(item, types)
                    if isinstance(item, dict)
                    else self.redact(item, types)
                    if isinstance(item, str)
                    else item
                    for item in value
                ]
            else:
                redacted[key] = value

        return redacted


# 全局脱敏器实例
_redactor = SensitiveDataRedactor()


def redact_sensitive_data(text: str, types: Optional[List[str]] = None) -> str:
    """脱敏敏感数据"""
    return _redactor.redact(text, types)


def redact_dict(data: Dict[str, Any], types: Optional[List[str]] = None) -> Dict[str, Any]:
    """脱敏字典中的敏感数据"""
    return _redactor.redact_dict(data, types)
