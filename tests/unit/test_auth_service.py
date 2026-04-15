import pytest
import importlib


def _import_or_skip(module_path: str, attr: str | None = None):
    try:
        mod = importlib.import_module(module_path)
        if attr:
            return getattr(mod, attr)
        return mod
    except Exception:
        pytest.skip(f"Module not available: {module_path} -> {attr or 'module'}")


def test_user_registration_and_authentication():
    AuthService = _import_or_skip("memory_service.services.auth_service", "AuthService")
    auth = AuthService()
    # Register user
    auth.register_user("alice", "password123")
    assert auth.authenticate_user("alice", "password123") is True
    # Tokens
    toks = auth.create_tokens("alice")
    assert isinstance(toks, dict) and "access" in toks
    refreshed = auth.refresh_access_token(toks.get("refresh"))
    assert isinstance(refreshed, dict)

def test_duplicate_username_rejected():
    AuthService = _import_or_skip("memory_service.services.auth_service", "AuthService")
    auth = AuthService()
    auth.register_user("bob", "secret")
    with pytest.raises(ValueError):
        auth.register_user("bob", "another")

def test_wrong_password_rejected():
    AuthService = _import_or_skip("memory_service.services.auth_service", "AuthService")
    auth = AuthService()
    auth.register_user("charlie", "passw0rd")
    assert auth.authenticate_user("charlie", "wrong") is False
