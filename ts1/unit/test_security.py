"""Unit tests for memory_service.core.security module."""

import time
from datetime import datetime, timezone

import jwt as pyjwt
import pytest

from memory_service.core.security import (
    create_jwt,
    decode_jwt,
    datetime_to_timestamp,
    generate_api_key,
    generate_token_key,
    hash_password,
    redact_dict,
    redact_sensitive_data,
    timestamp_to_datetime,
    utc_now,
    verify_password,
    SensitiveDataRedactor,
)


# ---------------------------------------------------------------------------
# Password hashing
# ---------------------------------------------------------------------------

class TestHashPassword:
    def test_format_contains_dollar(self):
        result = hash_password("secret123")
        assert "$" in result

    def test_deterministic_with_known_salt(self):
        result1 = hash_password("pw", salt="abcd")
        result2 = hash_password("pw", salt="abcd")
        assert result1 == result2

    def test_different_salts_different_hashes(self):
        h1 = hash_password("pw", salt="salt1")
        h2 = hash_password("pw", salt="salt2")
        assert h1 != h2


class TestVerifyPassword:
    def test_correct_password(self):
        hashed = hash_password("my_pass")
        assert verify_password("my_pass", hashed) is True

    def test_wrong_password(self):
        hashed = hash_password("my_pass")
        assert verify_password("wrong", hashed) is False

    def test_malformed_hash_returns_false(self):
        assert verify_password("pw", "no_dollar_here") is False

    def test_empty_hash_returns_false(self):
        assert verify_password("pw", "") is False


# ---------------------------------------------------------------------------
# JWT
# ---------------------------------------------------------------------------

class TestCreateJWT:
    def test_returns_string(self):
        token = create_jwt({"sub": "user1"}, secret="test-secret")
        assert isinstance(token, str)

    def test_token_is_decodable(self):
        token = create_jwt({"sub": "user1"}, secret="test-secret")
        payload = decode_jwt(token, "test-secret")
        assert payload["sub"] == "user1"

    def test_custom_expiration(self):
        token = create_jwt({"sub": "u"}, secret="s", expiration_minutes=120)
        payload = decode_jwt(token, "s")
        assert "exp" in payload
        assert "iat" in payload

    def test_wrong_secret_fails(self):
        token = create_jwt({"sub": "u"}, secret="secret1")
        with pytest.raises(pyjwt.InvalidTokenError):
            decode_jwt(token, "wrong_secret")


class TestDecodeJWT:
    def test_expired_token_raises(self):
        token = create_jwt({"sub": "u"}, secret="s", expiration_minutes=-1)
        with pytest.raises(pyjwt.ExpiredSignatureError):
            decode_jwt(token, "s")

    def test_custom_algorithm(self):
        token = create_jwt({"sub": "u"}, secret="s", algorithm="HS256")
        payload = decode_jwt(token, "s", algorithms=["HS256"])
        assert payload["sub"] == "u"


# ---------------------------------------------------------------------------
# API Key / Token Key generation
# ---------------------------------------------------------------------------

class TestGenerateApiKey:
    def test_default_prefix(self):
        key = generate_api_key()
        assert key.startswith("sk_")

    def test_custom_prefix(self):
        key = generate_api_key(prefix="pk")
        assert key.startswith("pk_")

    def test_uniqueness(self):
        keys = {generate_api_key() for _ in range(20)}
        assert len(keys) == 20


class TestGenerateTokenKey:
    def test_default_permission(self):
        key = generate_token_key()
        assert key.startswith("tk_rw_")

    def test_custom_permission(self):
        key = generate_token_key(permission="admin")
        assert key.startswith("tk_admin_")

    def test_uniqueness(self):
        keys = {generate_token_key() for _ in range(20)}
        assert len(keys) == 20


# ---------------------------------------------------------------------------
# Timestamp helpers
# ---------------------------------------------------------------------------

class TestUtcNow:
    def test_returns_utc_datetime(self):
        now = utc_now()
        assert isinstance(now, datetime)
        assert now.tzinfo is not None


class TestTimestampConversions:
    def test_roundtrip(self):
        now = datetime(2025, 6, 15, 12, 0, 0, tzinfo=timezone.utc)
        ts = datetime_to_timestamp(now)
        dt = timestamp_to_datetime(ts)
        assert dt.year == now.year
        assert dt.month == now.month
        assert dt.day == now.day


# ---------------------------------------------------------------------------
# SensitiveDataRedactor
# ---------------------------------------------------------------------------

class TestSensitiveDataRedactor:
    def test_redact_email(self):
        r = SensitiveDataRedactor()
        result = r.redact("Contact user@example.com please", types=["email"])
        assert "user@example.com" not in result
        assert "user***" in result

    def test_redact_phone(self):
        r = SensitiveDataRedactor()
        result = r.redact("Phone: 13812345678", types=["phone"])
        assert "13812345678" not in result
        assert "138****5678" in result

    def test_redact_ip(self):
        r = SensitiveDataRedactor()
        result = r.redact("Server at 192.168.1.100", types=["ip"])
        assert "192.168.1.100" not in result

    def test_redact_api_key(self):
        r = SensitiveDataRedactor()
        result = r.redact("Key: sk_abcdef1234567890", types=["api_key"])
        assert "abcdef1234567890" not in result

    def test_redact_jwt_token(self):
        r = SensitiveDataRedactor()
        token = create_jwt({"sub": "u"}, secret="s")
        result = r.redact(f"Bearer {token}", types=["jwt"])
        # Should not contain the raw token
        assert token not in result

    def test_redact_all_types_when_none_specified(self):
        r = SensitiveDataRedactor()
        text = "user@example.com 13812345678"
        result = r.redact(text)
        assert "user@example.com" not in result
        assert "13812345678" not in result

    def test_redact_dict_masks_sensitive_keys(self):
        r = SensitiveDataRedactor()
        data = {"username": "alice", "password": "secret123"}
        result = r.redact_dict(data)
        assert result["username"] == "alice"
        assert result["password"] == "***"

    def test_redact_dict_nested(self):
        r = SensitiveDataRedactor()
        data = {"user": {"email": "test@example.com"}}
        result = r.redact_dict(data)
        assert "test@example.com" not in result["user"]["email"]


class TestRedactSensitiveDataHelper:
    def test_redact_email_via_helper(self):
        result = redact_sensitive_data("Email: a@b.com", types=["email"])
        assert "a@b.com" not in result

    def test_redact_dict_via_helper(self):
        result = redact_dict({"token": "abc123"})
        assert result["token"] == "***"
