"""
Integration tests for AuthService.

AuthService is fully in-memory (JSON-backed), so no external services needed.
Tests cover: register, authenticate (returns AuthUser not bool), create_tokens
(returns access_token/refresh_token keys), refresh_access_token,
validate_access_token, create_api_key, list_users, update_user_roles/status.
"""

from __future__ import annotations

import pytest

from memory_service.core.exceptions import AuthenticationError, NotFoundError, ValidationError
from memory_service.services.auth_service import AuthService, AuthUser


# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------

@pytest.fixture
def auth_service() -> AuthService:
    """Fresh AuthService instance for each test (no file persistence)."""
    return AuthService(
        jwt_secret="test-secret-for-integration",
        access_token_minutes=60,
        refresh_token_minutes=10080,
    )


@pytest.fixture
def registered_user(auth_service: AuthService) -> AuthUser:
    """Pre-registered user for reuse across tests."""
    return auth_service.register_user(
        username="integ_user",
        email="integ@example.com",
        password="SecureP@ss123",
    )


# ---------------------------------------------------------------------------
# 1. Registration
# ---------------------------------------------------------------------------

class TestRegisterUser:
    def test_register_success(self, auth_service: AuthService):
        user = auth_service.register_user("alice", "alice@test.com", "pass123")
        assert isinstance(user, AuthUser)
        assert user.username == "alice"
        assert user.email == "alice@test.com"
        assert user.user_id.startswith("user_")
        assert user.roles == ["user"]
        assert user.is_active is True

    def test_register_duplicate_username_raises(self, auth_service: AuthService):
        auth_service.register_user("bob", "bob@test.com", "pass")
        with pytest.raises(ValidationError, match="Username.*already exists"):
            auth_service.register_user("bob", "bob2@test.com", "pass")

    def test_register_duplicate_email_raises(self, auth_service: AuthService):
        auth_service.register_user("carol", "carol@test.com", "pass")
        with pytest.raises(ValidationError, match="Email.*already registered"):
            auth_service.register_user("carol2", "carol@test.com", "pass")

    def test_register_password_is_hashed(self, auth_service: AuthService):
        user = auth_service.register_user("dave", "dave@test.com", "plaintext")
        assert "$" in user.password_hash  # salt$hash format
        assert "plaintext" not in user.password_hash


# ---------------------------------------------------------------------------
# 2. Authentication — returns AuthUser (NOT bool)
# ---------------------------------------------------------------------------

class TestAuthenticateUser:
    def test_authenticate_returns_auth_user(self, auth_service: AuthService, registered_user: AuthUser):
        result = auth_service.authenticate_user("integ_user", "SecureP@ss123")
        assert isinstance(result, AuthUser)
        assert result.user_id == registered_user.user_id
        assert result.username == "integ_user"

    def test_authenticate_wrong_password_raises(self, auth_service: AuthService, registered_user: AuthUser):
        with pytest.raises(AuthenticationError):
            auth_service.authenticate_user("integ_user", "wrong_password")

    def test_authenticate_unknown_user_raises(self, auth_service: AuthService):
        with pytest.raises(AuthenticationError, match="Invalid username or password"):
            auth_service.authenticate_user("ghost", "any_password")

    def test_authenticate_disabled_user_raises(self, auth_service: AuthService, registered_user: AuthUser):
        auth_service.update_user_status(registered_user.user_id, is_active=False)
        with pytest.raises(AuthenticationError, match="disabled"):
            auth_service.authenticate_user("integ_user", "SecureP@ss123")


# ---------------------------------------------------------------------------
# 3. Token creation — keys: access_token, refresh_token
# ---------------------------------------------------------------------------

class TestCreateTokens:
    def test_create_tokens_has_correct_keys(self, auth_service: AuthService, registered_user: AuthUser):
        tokens = auth_service.create_tokens(registered_user)
        assert "access_token" in tokens
        assert "refresh_token" in tokens
        assert "token_type" in tokens
        assert tokens["token_type"] == "bearer"

    def test_create_tokens_access_token_is_jwt(self, auth_service: AuthService, registered_user: AuthUser):
        tokens = auth_service.create_tokens(registered_user)
        # JWT has 3 base64 segments separated by dots
        parts = tokens["access_token"].split(".")
        assert len(parts) == 3

    def test_create_tokens_refresh_starts_with_prefix(self, auth_service: AuthService, registered_user: AuthUser):
        tokens = auth_service.create_tokens(registered_user)
        assert tokens["refresh_token"].startswith("refresh_")

    def test_create_tokens_includes_user_info(self, auth_service: AuthService, registered_user: AuthUser):
        tokens = auth_service.create_tokens(registered_user)
        user_info = tokens["user"]
        assert user_info["user_id"] == registered_user.user_id
        assert user_info["username"] == "integ_user"
        assert "api_key" in tokens


# ---------------------------------------------------------------------------
# 4. Validate access token
# ---------------------------------------------------------------------------

class TestValidateAccessToken:
    def test_validate_valid_token(self, auth_service: AuthService, registered_user: AuthUser):
        tokens = auth_service.create_tokens(registered_user)
        payload = auth_service.validate_access_token(tokens["access_token"])
        assert payload["sub"] == registered_user.user_id
        assert payload["type"] == "access"

    def test_validate_invalid_token_raises(self, auth_service: AuthService):
        with pytest.raises(AuthenticationError):
            auth_service.validate_access_token("this.is.not.a.jwt")

    def test_validate_wrong_type_token_raises(self, auth_service: AuthService, registered_user: AuthUser):
        from memory_service.core.security import create_jwt
        bad_token = create_jwt({"sub": "x", "type": "refresh"}, auth_service._jwt_secret, 60)
        with pytest.raises(AuthenticationError, match="Invalid token type"):
            auth_service.validate_access_token(bad_token)


# ---------------------------------------------------------------------------
# 5. Refresh token
# ---------------------------------------------------------------------------

class TestRefreshAccessToken:
    def test_refresh_returns_new_token_pair(self, auth_service: AuthService, registered_user: AuthUser):
        tokens = auth_service.create_tokens(registered_user)
        refreshed = auth_service.refresh_access_token(tokens["refresh_token"])
        assert "access_token" in refreshed
        assert "refresh_token" in refreshed
        assert "user" in refreshed
        # Refresh token must differ (new random value)
        assert refreshed["refresh_token"] != tokens["refresh_token"]
        # Verify the new access token is valid
        payload = auth_service.validate_access_token(refreshed["access_token"])
        assert payload["sub"] == registered_user.user_id

    def test_refresh_with_invalid_format_raises(self, auth_service: AuthService):
        with pytest.raises(AuthenticationError, match="Invalid refresh token format"):
            auth_service.refresh_access_token("not_a_refresh_token")

    def test_refresh_with_unknown_token_raises(self, auth_service: AuthService):
        with pytest.raises(AuthenticationError, match="not found"):
            auth_service.refresh_access_token("refresh_deadbeef12345678_baddata")


# ---------------------------------------------------------------------------
# 6. API Key management
# ---------------------------------------------------------------------------

class TestCreateApiKey:
    def test_create_api_key_returns_key_info(self, auth_service: AuthService, registered_user: AuthUser):
        result = auth_service.create_api_key(registered_user.user_id, "my-key")
        assert "api_key" in result
        assert result["api_key"].startswith("sk_")
        assert "key_id" in result
        assert "key_prefix" in result
        assert "token_permission" in result

    def test_create_api_key_for_unknown_user_raises(self, auth_service: AuthService):
        with pytest.raises(NotFoundError):
            auth_service.create_api_key("nonexistent_user", "key")


# ---------------------------------------------------------------------------
# 7. User management
# ---------------------------------------------------------------------------

class TestUserManagement:
    def test_list_users_returns_paginated(self, auth_service: AuthService):
        for i in range(5):
            auth_service.register_user(f"user_{i}", f"u{i}@test.com", "pass")
        users, total = auth_service.list_users(skip=0, limit=3)
        assert len(users) == 3
        assert total == 5

    def test_list_users_skip(self, auth_service: AuthService):
        for i in range(4):
            auth_service.register_user(f"skipuser_{i}", f"su{i}@test.com", "pass")
        users, total = auth_service.list_users(skip=2, limit=10)
        assert total == 4
        assert len(users) == 2

    def test_update_user_roles(self, auth_service: AuthService, registered_user: AuthUser):
        updated = auth_service.update_user_roles(registered_user.user_id, ["admin", "user"])
        assert updated.roles == ["admin", "user"]

    def test_update_user_status_deactivate(self, auth_service: AuthService, registered_user: AuthUser):
        updated = auth_service.update_user_status(registered_user.user_id, is_active=False)
        assert updated.is_active is False

    def test_update_user_status_reactivate(self, auth_service: AuthService, registered_user: AuthUser):
        auth_service.update_user_status(registered_user.user_id, is_active=False)
        updated = auth_service.update_user_status(registered_user.user_id, is_active=True)
        assert updated.is_active is True
