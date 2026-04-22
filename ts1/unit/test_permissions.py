"""Unit tests for memory_service.core.permissions module."""

import pytest

from memory_service.core.constants import TokenPermission, VisibilityScope
from memory_service.core.exceptions import PermissionDeniedError
from memory_service.core.permissions import (
    AuthPrincipal,
    PermissionChecker,
    TokenValidator,
    get_permission_checker,
    get_token_validator,
)
from memory_service.core.security import create_jwt


# ---------------------------------------------------------------------------
# AuthPrincipal
# ---------------------------------------------------------------------------

class TestAuthPrincipal:
    def test_basic_construction(self):
        ap = AuthPrincipal(subject_id="user1")
        assert ap.subject_id == "user1"
        assert ap.token_permission == TokenPermission.READ

    def test_can_read_with_read_permission(self):
        ap = AuthPrincipal(subject_id="u", token_permission=TokenPermission.READ)
        assert ap.can_read is True

    def test_cannot_write_with_read_permission(self):
        ap = AuthPrincipal(subject_id="u", token_permission=TokenPermission.READ)
        assert ap.can_write is False

    def test_can_write_with_rw_permission(self):
        ap = AuthPrincipal(subject_id="u", token_permission=TokenPermission.RW)
        assert ap.can_read is True
        assert ap.can_write is True

    def test_is_admin_via_permission(self):
        ap = AuthPrincipal(subject_id="u", token_permission=TokenPermission.ADMIN)
        assert ap.is_admin is True

    def test_is_admin_via_role(self):
        ap = AuthPrincipal(
            subject_id="u",
            token_permission=TokenPermission.READ,
            roles={"admin"},
        )
        assert ap.is_admin is True

    def test_has_permission_admin_bypass(self):
        ap = AuthPrincipal(subject_id="u", token_permission=TokenPermission.ADMIN)
        assert ap.has_permission("anything") is True

    def test_has_permission_read(self):
        ap = AuthPrincipal(subject_id="u", token_permission=TokenPermission.READ)
        assert ap.has_permission("memory:read") is True
        assert ap.has_permission("memory:write") is False

    def test_has_permission_write(self):
        ap = AuthPrincipal(subject_id="u", token_permission=TokenPermission.WRITE)
        assert ap.has_permission("memory:write") is True
        assert ap.has_permission("memory:read") is False

    def test_has_permission_unknown_returns_false(self):
        ap = AuthPrincipal(subject_id="u", token_permission=TokenPermission.READ)
        assert ap.has_permission("unknown:perm") is False


# ---------------------------------------------------------------------------
# PermissionChecker
# ---------------------------------------------------------------------------

class TestPermissionChecker:
    def test_admin_has_all_permissions(self):
        checker = PermissionChecker()
        admin = AuthPrincipal(subject_id="a", token_permission=TokenPermission.ADMIN)
        assert checker.has_permission(admin, "memory:read") is True
        assert checker.has_permission(admin, "memory:write") is True

    def test_read_permission_blocked_for_non_reader(self):
        """PermissionChecker blocks 'memory:read' when principal lacks can_read."""
        checker = PermissionChecker()
        writer = AuthPrincipal(subject_id="u", token_permission=TokenPermission.WRITE)
        assert checker.has_permission(writer, "memory:read") is False

    def test_write_permission_blocked_for_non_writer(self):
        """PermissionChecker blocks 'memory:write' when principal lacks can_write."""
        checker = PermissionChecker()
        reader = AuthPrincipal(subject_id="u", token_permission=TokenPermission.READ)
        assert checker.has_permission(reader, "memory:write") is False

    def test_read_granted_via_scope(self):
        """Token permission alone doesn't grant; scope membership does."""
        checker = PermissionChecker()
        reader = AuthPrincipal(
            subject_id="u",
            token_permission=TokenPermission.READ,
            scopes={"memory:read"},
        )
        assert checker.has_permission(reader, "memory:read") is True

    def test_role_based_permission(self):
        """Role-based permission is checked when token permission doesn't block."""
        checker = PermissionChecker()
        checker.register_role_permissions("editor", {"memory:read"})
        user = AuthPrincipal(
            subject_id="u",
            token_permission=TokenPermission.RW,  # RW passes the token gate
            roles={"editor"},
        )
        assert checker.has_permission(user, "memory:read") is True

    def test_role_permission_blocked_by_token_gate(self):
        """Even with role granting write, READ token is blocked at token gate."""
        checker = PermissionChecker()
        checker.register_role_permissions("editor", {"memory:write"})
        user = AuthPrincipal(
            subject_id="u",
            token_permission=TokenPermission.READ,
            roles={"editor"},
        )
        assert checker.has_permission(user, "memory:write") is False

    def test_scope_based_permission(self):
        checker = PermissionChecker()
        user = AuthPrincipal(
            subject_id="u",
            token_permission=TokenPermission.READ,
            scopes={"custom:action"},
        )
        assert checker.has_permission(user, "custom:action") is True

    def test_require_permission_raises(self):
        checker = PermissionChecker()
        reader = AuthPrincipal(subject_id="u", token_permission=TokenPermission.READ)
        with pytest.raises(PermissionDeniedError) as exc_info:
            checker.require_permission(reader, "memory:write")
        assert "memory:write" in str(exc_info.value)

    def test_require_permission_passes_for_admin(self):
        checker = PermissionChecker()
        admin = AuthPrincipal(subject_id="u", token_permission=TokenPermission.ADMIN)
        checker.require_permission(admin, "memory:write")  # no raise

    def test_require_permission_passes_via_scope(self):
        checker = PermissionChecker()
        writer = AuthPrincipal(
            subject_id="u",
            token_permission=TokenPermission.WRITE,
            scopes={"memory:write"},
        )
        checker.require_permission(writer, "memory:write")  # no raise


class TestPermissionCheckerScopeAccess:
    def test_global_accessible_by_all(self):
        checker = PermissionChecker()
        reader = AuthPrincipal(subject_id="u", token_permission=TokenPermission.READ)
        assert checker.check_scope_access(reader, VisibilityScope.GLOBAL) is True

    def test_private_by_creator(self):
        checker = PermissionChecker()
        reader = AuthPrincipal(subject_id="user1", token_permission=TokenPermission.READ)
        assert checker.check_scope_access(
            reader, VisibilityScope.PRIVATE, resource_creator_id="user1"
        ) is True

    def test_private_denied_for_others(self):
        checker = PermissionChecker()
        reader = AuthPrincipal(subject_id="user1", token_permission=TokenPermission.READ)
        assert checker.check_scope_access(
            reader, VisibilityScope.PRIVATE, resource_creator_id="user2"
        ) is False

    def test_admin_bypasses_scope(self):
        checker = PermissionChecker()
        admin = AuthPrincipal(subject_id="a", token_permission=TokenPermission.ADMIN)
        assert checker.check_scope_access(
            admin, VisibilityScope.PRIVATE, resource_creator_id="someone_else"
        ) is True


# ---------------------------------------------------------------------------
# TokenValidator
# ---------------------------------------------------------------------------

class TestTokenValidator:
    @pytest.mark.asyncio
    async def test_validate_token_key_read(self):
        validator = TokenValidator()
        principal = await validator.validate("tk_read")
        assert principal.token_permission == TokenPermission.READ
        assert principal.auth_type == "token_key"

    @pytest.mark.asyncio
    async def test_validate_token_key_rw(self):
        validator = TokenValidator()
        principal = await validator.validate("tk_rw")
        assert principal.token_permission == TokenPermission.RW

    @pytest.mark.asyncio
    async def test_validate_token_key_admin(self):
        validator = TokenValidator()
        principal = await validator.validate("tk_admin")
        assert principal.token_permission == TokenPermission.ADMIN

    @pytest.mark.asyncio
    async def test_validate_api_key(self):
        validator = TokenValidator()
        validator.set_token_store({"placeholder": True})
        principal = await validator.validate("sk_abc123def456")
        assert principal.auth_type == "api_key"
        assert principal.token_permission == TokenPermission.RW

    @pytest.mark.asyncio
    async def test_validate_api_key_without_store_raises(self):
        validator = TokenValidator()
        with pytest.raises(ValueError, match="Token store not set"):
            await validator.validate("sk_abc123")

    @pytest.mark.asyncio
    async def test_validate_jwt(self):
        secret = "test-secret-key"
        validator = TokenValidator()
        token = create_jwt(
            {"sub": "user1", "username": "alice", "roles": ["editor"]},
            secret=secret,
        )
        principal = await validator.validate_jwt(token, secret)
        assert principal.subject_id == "user1"
        assert principal.username == "alice"
        assert "editor" in principal.roles

    @pytest.mark.asyncio
    async def test_validate_jwt_permission_mapping(self):
        secret = "s"
        validator = TokenValidator()
        token = create_jwt({"sub": "u", "permission": "read_write"}, secret=secret)
        principal = await validator.validate_jwt(token, secret)
        assert principal.token_permission == TokenPermission.RW

    @pytest.mark.asyncio
    async def test_validate_jwt_invalid_raises(self):
        validator = TokenValidator()
        with pytest.raises(PermissionDeniedError):
            await validator.validate_jwt("invalid.jwt.token", "secret")


# ---------------------------------------------------------------------------
# Global instances
# ---------------------------------------------------------------------------

class TestGlobalInstances:
    def test_get_permission_checker(self):
        checker = get_permission_checker()
        assert isinstance(checker, PermissionChecker)

    def test_get_token_validator(self):
        validator = get_token_validator()
        assert isinstance(validator, TokenValidator)
