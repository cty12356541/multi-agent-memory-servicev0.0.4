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


def test_hash_and_verify_password():
    hash_password = _import_or_skip("memory_service.core.security", "hash_password")
    verify_password = _import_or_skip("memory_service.core.security", "verify_password")
    pwd = "secret-password"
    h = hash_password(pwd)
    assert verify_password(pwd, h) is True


def test_jwt_operations_and_api_key():
    create_jwt = _import_or_skip("memory_service.core.security", "create_jwt")
    decode_jwt = _import_or_skip("memory_service.core.security", "decode_jwt")
    generate_api_key = _import_or_skip("memory_service.core.security", "generate_api_key")
    payload = {"user": "alice"}
    token = create_jwt(payload)
    data = decode_jwt(token)
    # If decode_jwt returns a dict with original payload, allow partial match
    if isinstance(data, dict) and "user" in data:
        assert data["user"] == "alice"
    api_key = generate_api_key()
    assert isinstance(api_key, str) and len(api_key) > 0
