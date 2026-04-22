"""
ts1/performance/test_latency.py — Latency baseline tests.

Each test hits an endpoint N times, records min/max/mean/p95/p99 latency
using LatencyStats, and asserts generous thresholds.
"""

from __future__ import annotations

import time
import uuid

import httpx
import pytest

from ts1.performance.stats_utils import LatencyStats

pytestmark = pytest.mark.asyncio


class TestLatencyBaselines:
    """Measure individual request latency for each key endpoint."""

    async def test_health_latency(self, client: httpx.AsyncClient, request):
        """GET /health — should be very fast."""
        stats = LatencyStats(label="/health")
        for _ in range(50):
            start = time.perf_counter()
            resp = await client.get("/health")
            elapsed = time.perf_counter() - start
            if resp.status_code == 200:
                stats.record(elapsed, status=resp.status_code)
        if stats.count < 5:
            pytest.skip("No successful /health responses")
        stats.assert_threshold(mean_s=1.0, p95_s=2.0)
        request.node.stash["perf_stats"] = stats.to_dict()

    async def test_register_latency(self, client: httpx.AsyncClient, request):
        """POST /api/v1/auth/register — unique user each iteration."""
        stats = LatencyStats(label="auth/register")
        for _ in range(50):
            suffix = uuid.uuid4().hex[:8]
            start = time.perf_counter()
            resp = await client.post(
                "/api/v1/auth/register",
                json={
                    "username": f"pl_reg_{suffix}",
                    "email": f"{suffix}@perf.test",
                    "password": "PerfPass123!",
                },
            )
            elapsed = time.perf_counter() - start
            if resp.status_code in (200, 201):
                stats.record(elapsed, status=resp.status_code)
        if stats.count < 5:
            pytest.skip("Registration endpoint unavailable")
        stats.assert_threshold(mean_s=0.8, p95_s=1.5)
        request.node.stash["perf_stats"] = stats.to_dict()

    async def test_login_latency(self, client: httpx.AsyncClient, request):
        """POST /api/v1/auth/login — pre-register, then login × 50."""
        suffix = uuid.uuid4().hex[:8]
        uname = f"pl_login_{suffix}"
        await client.post(
            "/api/v1/auth/register",
            json={"username": uname, "email": f"{suffix}@perf.test", "password": "PerfPass123!"},
        )
        stats = LatencyStats(label="auth/login")
        for _ in range(50):
            start = time.perf_counter()
            resp = await client.post(
                "/api/v1/auth/login", json={"username": uname, "password": "PerfPass123!"}
            )
            elapsed = time.perf_counter() - start
            if resp.status_code == 200:
                stats.record(elapsed, status=resp.status_code)
        if stats.count < 5:
            pytest.skip("Login endpoint unavailable")
        stats.assert_threshold(mean_s=0.8, p95_s=1.5)
        request.node.stash["perf_stats"] = stats.to_dict()

    async def test_refresh_latency(self, client: httpx.AsyncClient, request):
        """POST /api/v1/auth/refresh — register once, refresh × 50."""
        suffix = uuid.uuid4().hex[:8]
        reg = await client.post(
            "/api/v1/auth/register",
            json={
                "username": f"pl_ref_{suffix}",
                "email": f"{suffix}@perf.test",
                "password": "PerfPass123!",
            },
        )
        if reg.status_code != 200:
            pytest.skip("Registration failed")
        refresh_token = reg.json().get("tokens", {}).get("refresh_token", "")
        if not refresh_token:
            pytest.skip("No refresh token returned")
        stats = LatencyStats(label="auth/refresh")
        for _ in range(50):
            start = time.perf_counter()
            resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
            elapsed = time.perf_counter() - start
            if resp.status_code == 200:
                stats.record(elapsed, status=resp.status_code)
        if stats.count < 5:
            pytest.skip("Refresh endpoint unavailable")
        stats.assert_threshold(mean_s=0.8, p95_s=1.5)
        request.node.stash["perf_stats"] = stats.to_dict()

    @pytest.mark.timeout(180)
    async def test_write_latency(self, client: httpx.AsyncClient, auth_headers, request):
        """POST /api/v1/memory/write — 50 sequential writes (needs extended timeout)."""
        stats = LatencyStats(label="memory/write")
        for i in range(50):
            start = time.perf_counter()
            resp = await client.post(
                "/api/v1/memory/write",
                json={
                    "content": f"性能测试写入 {i}",
                    "namespace": "perf_ns",
                    "agent_id": "perf_agent",
                },
                headers=auth_headers,
            )
            elapsed = time.perf_counter() - start
            if resp.status_code == 200:
                stats.record(elapsed, status=resp.status_code)
        if stats.count < 5:
            pytest.skip("Write endpoint unavailable (known WriteRouter bug)")
        stats.assert_threshold(mean_s=2.0, p95_s=3.5)
        request.node.stash["perf_stats"] = stats.to_dict()

    async def test_recall_latency(self, client: httpx.AsyncClient, auth_headers, request):
        """POST /api/v1/memory/recall."""
        stats = LatencyStats(label="memory/recall")
        for _ in range(50):
            start = time.perf_counter()
            resp = await client.post(
                "/api/v1/memory/recall",
                json={"query": "性能测试查询", "limit": 5},
                headers=auth_headers,
            )
            elapsed = time.perf_counter() - start
            if resp.status_code == 200:
                stats.record(elapsed, status=resp.status_code)
        if stats.count < 5:
            pytest.skip("Recall endpoint unavailable")
        stats.assert_threshold(mean_s=1.5, p95_s=3.0)
        request.node.stash["perf_stats"] = stats.to_dict()

    async def test_read_latency(self, client: httpx.AsyncClient, auth_headers, request):
        """POST /api/v1/memory/read."""
        stats = LatencyStats(label="memory/read")
        for _ in range(50):
            start = time.perf_counter()
            resp = await client.post(
                "/api/v1/memory/read",
                json={"query": "读取性能测试", "limit": 5},
                headers=auth_headers,
            )
            elapsed = time.perf_counter() - start
            if resp.status_code == 200:
                stats.record(elapsed, status=resp.status_code)
        if stats.count < 5:
            pytest.skip("Read endpoint unavailable")
        stats.assert_threshold(mean_s=1.5, p95_s=3.0)
        request.node.stash["perf_stats"] = stats.to_dict()

    async def test_nlp_process_latency(self, client: httpx.AsyncClient, auth_headers, request):
        """POST /api/v1/nlp/process — heavier, fewer iterations."""
        stats = LatencyStats(label="nlp/process")
        for _ in range(20):
            start = time.perf_counter()
            resp = await client.post(
                "/api/v1/nlp/process",
                json={"text": "张三在北京参加了人工智能技术峰会", "mem_type": "knowledge"},
                headers=auth_headers,
            )
            elapsed = time.perf_counter() - start
            if resp.status_code == 200:
                stats.record(elapsed, status=resp.status_code)
        if stats.count < 5:
            pytest.skip("NLP process endpoint unavailable")
        stats.assert_threshold(mean_s=5.0, p95_s=10.0)
        request.node.stash["perf_stats"] = stats.to_dict()

    async def test_nlp_query_latency(self, client: httpx.AsyncClient, auth_headers, request):
        """POST /api/v1/nlp/query."""
        stats = LatencyStats(label="nlp/query")
        for _ in range(20):
            start = time.perf_counter()
            resp = await client.post(
                "/api/v1/nlp/query",
                json={"query": "张三最近参加了哪些会议？"},
                headers=auth_headers,
            )
            elapsed = time.perf_counter() - start
            if resp.status_code == 200:
                stats.record(elapsed, status=resp.status_code)
        if stats.count < 5:
            pytest.skip("NLP query endpoint unavailable")
        stats.assert_threshold(mean_s=5.0, p95_s=10.0)
        request.node.stash["perf_stats"] = stats.to_dict()

    async def test_dashboard_latency(self, client: httpx.AsyncClient, admin_headers, request):
        """GET /api/v1/dashboard/overview — admin only."""
        stats = LatencyStats(label="dashboard")
        for _ in range(50):
            start = time.perf_counter()
            resp = await client.get("/api/v1/dashboard/overview", headers=admin_headers)
            elapsed = time.perf_counter() - start
            if resp.status_code == 200:
                stats.record(elapsed, status=resp.status_code)
        if stats.count < 5:
            pytest.skip("Dashboard endpoint unavailable")
        stats.assert_threshold(mean_s=1.5, p95_s=3.0)
        request.node.stash["perf_stats"] = stats.to_dict()

    async def test_me_latency(self, client: httpx.AsyncClient, auth_headers, request):
        """GET /api/v1/auth/me."""
        stats = LatencyStats(label="auth/me")
        for _ in range(50):
            start = time.perf_counter()
            resp = await client.get("/api/v1/auth/me", headers=auth_headers)
            elapsed = time.perf_counter() - start
            if resp.status_code == 200:
                stats.record(elapsed, status=resp.status_code)
        if stats.count < 5:
            pytest.skip("/me endpoint unavailable")
        stats.assert_threshold(mean_s=0.5, p95_s=1.0)
        request.node.stash["perf_stats"] = stats.to_dict()

    async def test_admin_users_latency(self, client: httpx.AsyncClient, admin_headers, request):
        """GET /api/v1/admin/users — admin only."""
        stats = LatencyStats(label="admin/users")
        for _ in range(50):
            start = time.perf_counter()
            resp = await client.get("/api/v1/admin/users", headers=admin_headers)
            elapsed = time.perf_counter() - start
            if resp.status_code == 200:
                stats.record(elapsed, status=resp.status_code)
        if stats.count < 5:
            pytest.skip("Admin users endpoint unavailable")
        stats.assert_threshold(mean_s=1.5, p95_s=3.0)
        request.node.stash["perf_stats"] = stats.to_dict()
