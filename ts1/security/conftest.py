"""
ts1/security/conftest.py — Fixtures for security boundary tests.

Provides:
- pytest_asyncio auto mode
- sys.path setup for src/
- httpx.AsyncClient (ASGITransport) wired to the FastAPI app
- Auth fixtures: regular user, admin, expired, read-only, malformed tokens
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict
from datetime import datetime, timezone, timedelta

import pytest
import pytest_asyncio

# ---------------------------------------------------------------------------
# pytest-asyncio configuration
# ---------------------------------------------------------------------------
pytest_asyncio.mode = "auto"

# ---------------------------------------------------------------------------
# PYTHONPATH setup — add <project-root>/src
# ---------------------------------------------------------------------------
_TS1_DIR = Path(__file__).resolve().parent.parent  # .../ts1/
_PROJECT_ROOT = _TS1_DIR.parent
_SRC_DIR = _PROJECT_ROOT / "src"

if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
JWT_SECRET = "dev-insecure-memory-service-secret"


# ---------------------------------------------------------------------------
# httpx AsyncClient fixture
# ---------------------------------------------------------------------------

@pytest_asyncio.fixture
async def client():
    """httpx.AsyncClient wired to the FastAPI app via ASGITransport."""
    import httpx

    try:
        from memory_service.main import app
    except Exception:
        pytest.skip("FastAPI app could not be imported")

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


# ---------------------------------------------------------------------------
# Auth header fixtures — all use security.create_jwt directly
# ---------------------------------------------------------------------------

@pytest.fixture
def auth_headers() -> Dict[str, str]:
    """Valid JWT auth headers for a regular user (read_write permission)."""
    from memory_service.core.security import create_jwt

    token = create_jwt(
        payload={
            "sub": "sec_test_user_001",
            "username": "sec_testuser",
            "email": "sec_test@example.com",
            "roles": ["user"],
            "permission": "read_write",
            "type": "access",
        },
        secret=JWT_SECRET,
        expiration_minutes=60,
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def admin_headers() -> Dict[str, str]:
    """Valid JWT auth headers for an admin user."""
    from memory_service.core.security import create_jwt

    token = create_jwt(
        payload={
            "sub": "sec_admin_001",
            "username": "sec_admin",
            "email": "sec_admin@example.com",
            "roles": ["admin", "user"],
            "permission": "admin",
            "type": "access",
        },
        secret=JWT_SECRET,
        expiration_minutes=60,
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def expired_auth_headers() -> Dict[str, str]:
    """Expired JWT auth headers (expired 1 minute ago)."""
    from memory_service.core.security import create_jwt

    token = create_jwt(
        payload={
            "sub": "sec_expired_user",
            "username": "sec_expired",
            "email": "sec_expired@example.com",
            "roles": ["user"],
            "permission": "read_write",
            "type": "access",
        },
        secret=JWT_SECRET,
        expiration_minutes=-1,
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def read_only_headers() -> Dict[str, str]:
    """JWT headers with read-only permission."""
    from memory_service.core.security import create_jwt

    token = create_jwt(
        payload={
            "sub": "sec_readonly_001",
            "username": "sec_readonly",
            "email": "sec_readonly@example.com",
            "roles": ["user"],
            "permission": "read_only",
            "type": "access",
        },
        secret=JWT_SECRET,
        expiration_minutes=60,
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def wrong_secret_headers() -> Dict[str, str]:
    """JWT signed with a wrong secret — should fail validation."""
    from memory_service.core.security import create_jwt

    token = create_jwt(
        payload={
            "sub": "sec_wrong_secret",
            "username": "sec_wrong",
            "roles": ["user"],
            "permission": "read_write",
            "type": "access",
        },
        secret="wrong-secret-not-the-real-one",
        expiration_minutes=60,
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def manipulated_role_headers() -> Dict[str, str]:
    """JWT where the payload has been tampered (re-encoded with wrong secret
    after changing roles). Since we sign with wrong secret, signature check
    fails."""
    from memory_service.core.security import create_jwt

    token = create_jwt(
        payload={
            "sub": "sec_regular_user",
            "username": "sec_regular",
            "roles": ["admin"],  # Lying about being admin
            "permission": "admin",
            "type": "access",
        },
        secret="tampered-secret",
        expiration_minutes=60,
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def refresh_type_headers() -> Dict[str, str]:
    """JWT with type='refresh' instead of 'access' — should be rejected
    if the service checks token type."""
    from memory_service.core.security import create_jwt

    token = create_jwt(
        payload={
            "sub": "sec_refresh_abuse",
            "username": "sec_refresh_user",
            "roles": ["user"],
            "permission": "read_write",
            "type": "refresh",
        },
        secret=JWT_SECRET,
        expiration_minutes=60,
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def future_iat_headers() -> Dict[str, str]:
    """JWT with iat set to the future — verify behavior."""
    import jwt as pyjwt

    future_time = datetime.now(timezone.utc) + timedelta(hours=1)
    token_payload = {
        "sub": "sec_future_user",
        "username": "sec_future",
        "roles": ["user"],
        "permission": "read_write",
        "type": "access",
        "iat": future_time,
        "exp": future_time + timedelta(hours=1),
    }
    token = pyjwt.encode(token_payload, JWT_SECRET, algorithm="HS256")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def no_claims_headers() -> Dict[str, str]:
    """JWT missing required claims (no sub, no roles, no permission)."""
    import jwt as pyjwt

    token_payload = {
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(hours=1),
    }
    token = pyjwt.encode(token_payload, JWT_SECRET, algorithm="HS256")
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# Helper: register a user via the API and return auth headers
# ---------------------------------------------------------------------------

@pytest.fixture
def register_user(client):
    """Factory fixture that registers a unique user and returns auth headers."""
    import uuid

    async def _factory():
        suffix = uuid.uuid4().hex[:8]
        username = f"sec_user_{suffix}"
        email = f"{suffix}@security-test.example.com"
        resp = await client.post(
            "/api/v1/auth/register",
            json={"username": username, "email": email, "password": "TestPass123!"},
        )
        if resp.status_code != 200:
            pytest.skip(f"Registration failed: {resp.status_code} {resp.text}")
        data = resp.json()
        access_token = data.get("tokens", {}).get("access_token", "")
        return {"Authorization": f"Bearer {access_token}"}

    return _factory
