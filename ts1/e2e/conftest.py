"""
ts1/e2e/conftest.py — Tier-specific helpers for E2E lifecycle tests.

Inherits shared fixtures from ts1/conftest.py (client, auth_headers,
admin_headers, expired_auth_headers, etc.).
"""

from __future__ import annotations


def _unique_username() -> str:
    import uuid

    return f"e2e_user_{uuid.uuid4().hex[:8]}"


def _unique_email() -> str:
    import uuid

    return f"{uuid.uuid4().hex[:8]}@e2e.test"
