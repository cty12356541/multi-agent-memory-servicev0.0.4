"""
ts1/performance/conftest.py — Tier-specific hooks for performance baseline tests.
"""

from __future__ import annotations

# Note: pytest_plugins cannot be defined in non-top-level conftest (pytest >= 8.x).
# The report_hooks are imported explicitly by the performance test files instead.
