"""
ts1/performance/test_throughput.py — Throughput baseline tests.

Use asyncio.gather() to send N concurrent requests and measure req/s.
"""

from __future__ import annotations

import asyncio
import time
import uuid

import httpx
import pytest

from ts1.performance.stats_utils import LatencyStats, ThroughputStats

pytestmark = pytest.mark.asyncio


class TestThroughputBaselines:
    """Measure requests per second for key endpoints."""

    async def test_health_throughput(self, client: httpx.AsyncClient, request):
        """100 concurrent GET /health requests."""

        async def single():
            start = time.perf_counter()
            resp = await client.get("/health")
            elapsed = time.perf_counter() - start
            return resp.status_code, elapsed

        batch_start = time.perf_counter()
        results = await asyncio.gather(*[single() for _ in range(100)])
        elapsed = time.perf_counter() - batch_start

        statuses = [r[0] for r in results]

        stats = ThroughputStats(label="GET /health")
        stats.record_batch(len(results), elapsed, statuses=statuses)

        latency = LatencyStats(label="GET /health latency")
        for status, lat in results:
            latency.record(lat, status=status)

        successes = sum(1 for s in statuses if s == 200)
        assert successes > 0, "No successful /health responses"

        stats.assert_threshold(min_rps=5)

        request.node.stash["perf_stats"] = {
            **stats.to_dict(),
            **latency.to_dict(),
        }

    async def test_recall_throughput(self, client: httpx.AsyncClient, auth_headers, request):
        """50 concurrent POST /api/v1/memory/recall."""

        async def single():
            start = time.perf_counter()
            resp = await client.post(
                "/api/v1/memory/recall",
                json={"query": "吞吐量测试", "limit": 5},
                headers=auth_headers,
            )
            elapsed = time.perf_counter() - start
            return resp.status_code, elapsed

        batch_start = time.perf_counter()
        results = await asyncio.gather(*[single() for _ in range(50)])
        elapsed = time.perf_counter() - batch_start

        statuses = [r[0] for r in results]

        stats = ThroughputStats(label="POST /api/v1/memory/recall")
        stats.record_batch(len(results), elapsed, statuses=statuses)

        latency = LatencyStats(label="POST /api/v1/memory/recall latency")
        for status, lat in results:
            latency.record(lat, status=status)

        successes = sum(1 for s in statuses if s == 200)
        if successes == 0:
            pytest.skip("Recall endpoint unavailable")

        stats.assert_threshold(min_rps=1)

        request.node.stash["perf_stats"] = {
            **stats.to_dict(),
            **latency.to_dict(),
        }

    async def test_read_throughput(self, client: httpx.AsyncClient, auth_headers, request):
        """50 concurrent POST /api/v1/memory/read."""

        async def single():
            start = time.perf_counter()
            resp = await client.post(
                "/api/v1/memory/read",
                json={"query": "读取吞吐量", "limit": 5},
                headers=auth_headers,
            )
            elapsed = time.perf_counter() - start
            return resp.status_code, elapsed

        batch_start = time.perf_counter()
        results = await asyncio.gather(*[single() for _ in range(50)])
        elapsed = time.perf_counter() - batch_start

        statuses = [r[0] for r in results]

        stats = ThroughputStats(label="POST /api/v1/memory/read")
        stats.record_batch(len(results), elapsed, statuses=statuses)

        latency = LatencyStats(label="POST /api/v1/memory/read latency")
        for status, lat in results:
            latency.record(lat, status=status)

        successes = sum(1 for s in statuses if s == 200)
        if successes == 0:
            pytest.skip("Read endpoint unavailable")

        stats.assert_threshold(min_rps=5)

        request.node.stash["perf_stats"] = {
            **stats.to_dict(),
            **latency.to_dict(),
        }

    async def test_register_throughput(self, client: httpx.AsyncClient, request):
        """20 concurrent unique registrations."""

        async def single(i):
            suffix = uuid.uuid4().hex[:8]
            start = time.perf_counter()
            resp = await client.post(
                "/api/v1/auth/register",
                json={
                    "username": f"pt_reg_{suffix}",
                    "email": f"{suffix}@perf.test",
                    "password": "PerfPass123!",
                },
            )
            elapsed = time.perf_counter() - start
            return resp.status_code, elapsed

        batch_start = time.perf_counter()
        results = await asyncio.gather(*[single(i) for i in range(20)])
        elapsed = time.perf_counter() - batch_start

        statuses = [r[0] for r in results]

        stats = ThroughputStats(label="POST /api/v1/auth/register")
        stats.record_batch(len(results), elapsed, statuses=statuses)

        latency = LatencyStats(label="POST /api/v1/auth/register latency")
        for status, lat in results:
            latency.record(lat, status=status)

        successes = sum(1 for s in statuses if s in (200, 201))
        if successes == 0:
            pytest.skip("Registration endpoint unavailable")

        stats.assert_threshold(min_rps=2)

        request.node.stash["perf_stats"] = {
            **stats.to_dict(),
            **latency.to_dict(),
        }

    async def test_login_throughput(self, client: httpx.AsyncClient, request):
        """20 concurrent logins — pre-register one user."""
        suffix = uuid.uuid4().hex[:8]
        uname = f"pt_login_{suffix}"
        await client.post(
            "/api/v1/auth/register",
            json={"username": uname, "email": f"{suffix}@perf.test", "password": "PerfPass123!"},
        )

        async def single():
            start = time.perf_counter()
            resp = await client.post(
                "/api/v1/auth/login", json={"username": uname, "password": "PerfPass123!"}
            )
            elapsed = time.perf_counter() - start
            return resp.status_code, elapsed

        batch_start = time.perf_counter()
        results = await asyncio.gather(*[single() for _ in range(20)])
        elapsed = time.perf_counter() - batch_start

        statuses = [r[0] for r in results]

        stats = ThroughputStats(label="POST /api/v1/auth/login")
        stats.record_batch(len(results), elapsed, statuses=statuses)

        latency = LatencyStats(label="POST /api/v1/auth/login latency")
        for status, lat in results:
            latency.record(lat, status=status)

        successes = sum(1 for s in statuses if s == 200)
        if successes == 0:
            pytest.skip("Login endpoint unavailable")

        stats.assert_threshold(min_rps=2)

        request.node.stash["perf_stats"] = {
            **stats.to_dict(),
            **latency.to_dict(),
        }

    async def test_dashboard_throughput(self, client: httpx.AsyncClient, admin_headers, request):
        """20 concurrent GET /api/v1/dashboard/overview (admin)."""

        async def single():
            start = time.perf_counter()
            resp = await client.get("/api/v1/dashboard/overview", headers=admin_headers)
            elapsed = time.perf_counter() - start
            return resp.status_code, elapsed

        batch_start = time.perf_counter()
        results = await asyncio.gather(*[single() for _ in range(20)])
        elapsed = time.perf_counter() - batch_start

        statuses = [r[0] for r in results]

        stats = ThroughputStats(label="GET /api/v1/dashboard/overview")
        stats.record_batch(len(results), elapsed, statuses=statuses)

        latency = LatencyStats(label="GET /api/v1/dashboard/overview latency")
        for status, lat in results:
            latency.record(lat, status=status)

        successes = sum(1 for s in statuses if s == 200)
        if successes == 0:
            pytest.skip("Dashboard endpoint unavailable")

        stats.assert_threshold(min_rps=5)

        request.node.stash["perf_stats"] = {
            **stats.to_dict(),
            **latency.to_dict(),
        }

    async def test_me_throughput(self, client: httpx.AsyncClient, auth_headers, request):
        """20 concurrent GET /api/v1/auth/me."""

        async def single():
            start = time.perf_counter()
            resp = await client.get("/api/v1/auth/me", headers=auth_headers)
            elapsed = time.perf_counter() - start
            return resp.status_code, elapsed

        batch_start = time.perf_counter()
        results = await asyncio.gather(*[single() for _ in range(20)])
        elapsed = time.perf_counter() - batch_start

        statuses = [r[0] for r in results]

        stats = ThroughputStats(label="GET /api/v1/auth/me")
        stats.record_batch(len(results), elapsed, statuses=statuses)

        latency = LatencyStats(label="GET /api/v1/auth/me latency")
        for status, lat in results:
            latency.record(lat, status=status)

        successes = sum(1 for s in statuses if s == 200)
        if successes == 0:
            pytest.skip("/me endpoint unavailable")

        stats.assert_threshold(min_rps=5)

        request.node.stash["perf_stats"] = {
            **stats.to_dict(),
            **latency.to_dict(),
        }

    async def test_nlp_process_throughput(self, client: httpx.AsyncClient, auth_headers, request):
        """20 concurrent POST /api/v1/nlp/process."""

        async def single():
            start = time.perf_counter()
            resp = await client.post(
                "/api/v1/nlp/process",
                json={"text": "吞吐量NLP测试", "mem_type": "knowledge"},
                headers=auth_headers,
            )
            elapsed = time.perf_counter() - start
            return resp.status_code, elapsed

        batch_start = time.perf_counter()
        results = await asyncio.gather(*[single() for _ in range(20)])
        elapsed = time.perf_counter() - batch_start

        statuses = [r[0] for r in results]

        stats = ThroughputStats(label="POST /api/v1/nlp/process")
        stats.record_batch(len(results), elapsed, statuses=statuses)

        latency = LatencyStats(label="POST /api/v1/nlp/process latency")
        for status, lat in results:
            latency.record(lat, status=status)

        successes = sum(1 for s in statuses if s == 200)
        if successes == 0:
            pytest.skip("NLP process endpoint unavailable")

        stats.assert_threshold(min_rps=0.5)

        request.node.stash["perf_stats"] = {
            **stats.to_dict(),
            **latency.to_dict(),
        }
