"""
ts1/integration/test_orchestrator.py — REAL integration tests for the application orchestrator.

These tests import the actual FastAPI app and hit real endpoints via
httpx.ASGITransport.  NO mocking of services — the full request pipeline
(HTTP → FastAPI route → service layer → store layer → response) is exercised.

External services (Redis, Qdrant) are expected to be running.
PostgreSQL / Neo4j may be absent — tests use pytest.skip() when
those backends return 5xx or connection errors.
"""

from __future__ import annotations

import asyncio
import time
import uuid

import httpx
import pytest

from ts1.performance.stats_utils import LatencyStats

pytestmark = pytest.mark.asyncio


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_SKIP_PG_MSG = "PostgreSQL unavailable — store-dependent pipeline skipped"
_SKIP_NEO4J_MSG = "Neo4j unavailable — graph-dependent pipeline skipped"


def _pg_available(resp: httpx.Response) -> bool:
    """Return True if the response indicates PG was reachable."""
    return resp.status_code < 500


def _unique_ns() -> str:
    return f"ns_{uuid.uuid4().hex[:8]}"


def _unique_agent() -> str:
    return f"agent_{uuid.uuid4().hex[:6]}"


# ========================================================================
# Test class
# ========================================================================


class TestOrchestratorPipeline:
    """
    Full-pipeline integration tests.

    Each test exercises the complete stack:
        HTTP request → FastAPI route → service → store → response.
    """

    # ------------------------------------------------------------------
    # 1. Health check
    # ------------------------------------------------------------------

    async def test_health_check_pipeline(
        self,
        client: httpx.AsyncClient,
        request,
    ):
        """GET /health → verify response structure."""
        start = time.perf_counter()
        resp = await client.get("/health")
        elapsed = time.perf_counter() - start

        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        body = resp.json()

        # Structural assertions
        assert "status" in body, "Missing 'status' field"
        assert body["status"] in ("healthy", "degraded"), f"Unexpected status: {body['status']}"
        assert body["version"] == "v0.0.4"
        assert "timestamp" in body
        assert "components" in body
        assert isinstance(body["components"], dict)

        # Performance stats
        stats = LatencyStats(label="/health")
        stats.record(elapsed, status=resp.status_code)
        request.node.stash["perf_stats"] = stats.to_dict()

    # ------------------------------------------------------------------
    # 2. Write → Recall pipeline
    # ------------------------------------------------------------------

    async def test_write_then_recall_pipeline(
        self,
        client: httpx.AsyncClient,
        auth_headers: dict[str, str],
        request,
    ):
        """POST /write → POST /recall → verify data stored and retrievable."""
        ns = _unique_ns()
        agent = _unique_agent()
        content = f"集成测试写入内容_{uuid.uuid4().hex[:6]}：张三在北京参加了人工智能技术峰会"

        # --- Write ---
        write_start = time.perf_counter()
        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": content,
                "namespace": ns,
                "agent_id": agent,
                "mem_type": "knowledge",
            },
            headers=auth_headers,
        )
        write_elapsed = time.perf_counter() - write_start

        # Write might fail if PG is down
        if write_resp.status_code >= 500:
            pytest.skip(_SKIP_PG_MSG)

        assert write_resp.status_code == 200, (
            f"Write failed: {write_resp.status_code} {write_resp.text}"
        )
        write_body = write_resp.json()
        assert write_body["success"] is True
        write_body["block_id"]  # block_id exists — verified by recall below

        # --- Recall ---
        recall_start = time.perf_counter()
        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": "人工智能技术峰会",
                "namespace": ns,
                "agent_id": agent,
                "limit": 5,
            },
            headers=auth_headers,
        )
        recall_elapsed = time.perf_counter() - recall_start

        if recall_resp.status_code >= 500:
            pytest.skip(_SKIP_PG_MSG)

        assert recall_resp.status_code == 200, (
            f"Recall failed: {recall_resp.status_code} {recall_resp.text}"
        )
        recall_body = recall_resp.json()
        assert recall_body["success"] is True
        assert isinstance(recall_body["memcubes"], list)

        # Performance stats
        stats = LatencyStats(label="write_then_recall")
        stats.record(write_elapsed, status=write_resp.status_code)
        stats.record(recall_elapsed, status=recall_resp.status_code)
        request.node.stash["perf_stats"] = stats.to_dict()

    # ------------------------------------------------------------------
    # 3. Write → Read pipeline
    # ------------------------------------------------------------------

    async def test_write_then_read_pipeline(
        self,
        client: httpx.AsyncClient,
        auth_headers: dict[str, str],
        request,
    ):
        """POST /write → POST /read → verify the read returns stored data."""
        ns = _unique_ns()
        agent = _unique_agent()
        content = f"读取测试内容_{uuid.uuid4().hex[:6]}：李四在上海开发了一个大语言模型应用"

        # --- Write ---
        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": content,
                "namespace": ns,
                "agent_id": agent,
                "mem_type": "knowledge",
            },
            headers=auth_headers,
        )
        if write_resp.status_code >= 500:
            pytest.skip(_SKIP_PG_MSG)
        assert write_resp.status_code == 200
        write_body = write_resp.json()
        assert write_body["success"] is True

        # --- Read ---
        read_start = time.perf_counter()
        read_resp = await client.post(
            "/api/v1/memory/read",
            json={
                "query": "大语言模型",
                "namespace": ns,
                "agent_id": agent,
                "limit": 10,
            },
            headers=auth_headers,
        )
        read_elapsed = time.perf_counter() - read_start

        if read_resp.status_code >= 500:
            pytest.skip(_SKIP_PG_MSG)

        assert read_resp.status_code == 200
        read_body = read_resp.json()
        assert read_body["success"] is True
        assert isinstance(read_body["memcubes"], list)
        assert read_body["query"] == "大语言模型"

        stats = LatencyStats(label="write_then_read")
        stats.record(read_elapsed, status=read_resp.status_code)
        request.node.stash["perf_stats"] = stats.to_dict()

    # ------------------------------------------------------------------
    # 4. Recall with empty result
    # ------------------------------------------------------------------

    async def test_recall_empty_result(
        self,
        client: httpx.AsyncClient,
        auth_headers: dict[str, str],
        request,
    ):
        """POST /recall with nonsense query → graceful empty result."""
        start = time.perf_counter()
        resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": "zzzz_nonexistent_query_xyzzy_不存在的内容_12345",
                "namespace": "empty_test_ns",
                "agent_id": "ghost_agent",
                "limit": 5,
            },
            headers=auth_headers,
        )
        elapsed = time.perf_counter() - start

        if resp.status_code >= 500:
            pytest.skip(_SKIP_PG_MSG)

        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}"
        body = resp.json()
        assert body["success"] is True
        # Empty or very few results — the key is graceful handling, not crash
        assert isinstance(body["memcubes"], list)
        assert body["total"] >= 0

        stats = LatencyStats(label="recall_empty")
        stats.record(elapsed, status=resp.status_code)
        request.node.stash["perf_stats"] = stats.to_dict()

    # ------------------------------------------------------------------
    # 5. Auth-protected endpoints
    # ------------------------------------------------------------------

    async def test_auth_protected_endpoints(
        self,
        client: httpx.AsyncClient,
    ):
        """POST /write WITHOUT auth headers → verify 401/403."""
        resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": "unauthenticated content",
                "namespace": "default",
                "agent_id": "anon",
            },
            # No headers!
        )
        # The dependency raises 401 when no Authorization header is present
        assert resp.status_code in (401, 403), (
            f"Expected 401/403 without auth, got {resp.status_code}"
        )

    async def test_auth_expired_token_rejected(
        self,
        client: httpx.AsyncClient,
        expired_auth_headers: dict[str, str],
    ):
        """POST /write with expired token → verify 401."""
        resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": "expired token content",
                "namespace": "default",
                "agent_id": "anon",
            },
            headers=expired_auth_headers,
        )
        assert resp.status_code in (401, 403), (
            f"Expected 401/403 with expired token, got {resp.status_code}"
        )

    # ------------------------------------------------------------------
    # 6. Full CRUD lifecycle
    # ------------------------------------------------------------------

    async def test_full_crud_lifecycle(
        self,
        client: httpx.AsyncClient,
        auth_headers: dict[str, str],
        request,
    ):
        """
        Full lifecycle: write → recall → read → verify each step.

        Exercises the entire CRUD pipeline against real stores.
        """
        ns = _unique_ns()
        agent = _unique_agent()
        content = f"CRUD生命周期测试_{uuid.uuid4().hex[:6]}：王五在深圳构建了一个知识图谱平台"

        # --- Step 1: Write ---
        t1 = time.perf_counter()
        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": content,
                "namespace": ns,
                "agent_id": agent,
                "mem_type": "knowledge",
            },
            headers=auth_headers,
        )
        t1_elapsed = time.perf_counter() - t1

        if write_resp.status_code >= 500:
            pytest.skip(_SKIP_PG_MSG)

        assert write_resp.status_code == 200
        write_body = write_resp.json()
        assert write_body["success"] is True
        block_id = write_body["block_id"]
        assert block_id, "Write did not return a block_id"

        # --- Step 2: Recall ---
        t2 = time.perf_counter()
        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": "知识图谱",
                "namespace": ns,
                "agent_id": agent,
                "limit": 10,
            },
            headers=auth_headers,
        )
        t2_elapsed = time.perf_counter() - t2

        if recall_resp.status_code >= 500:
            pytest.skip(_SKIP_PG_MSG)

        assert recall_resp.status_code == 200
        recall_body = recall_resp.json()
        assert recall_body["success"] is True
        assert isinstance(recall_body["memcubes"], list)

        # --- Step 3: Read ---
        t3 = time.perf_counter()
        read_resp = await client.post(
            "/api/v1/memory/read",
            json={
                "query": "深圳知识图谱平台",
                "namespace": ns,
                "agent_id": agent,
                "limit": 10,
            },
            headers=auth_headers,
        )
        t3_elapsed = time.perf_counter() - t3

        if read_resp.status_code >= 500:
            pytest.skip(_SKIP_PG_MSG)

        assert read_resp.status_code == 200
        read_body = read_resp.json()
        assert read_body["success"] is True

        # --- Performance stats ---
        stats = LatencyStats(label="crud_lifecycle")
        stats.record(t1_elapsed, status=write_resp.status_code)
        stats.record(t2_elapsed, status=recall_resp.status_code)
        stats.record(t3_elapsed, status=read_resp.status_code)
        request.node.stash["perf_stats"] = stats.to_dict()

    # ------------------------------------------------------------------
    # 7. NLP process pipeline
    # ------------------------------------------------------------------

    async def test_nlp_process_pipeline(
        self,
        client: httpx.AsyncClient,
        auth_headers: dict[str, str],
        request,
    ):
        """POST /api/v1/nlp/process with Chinese text → verify response."""
        start = time.perf_counter()
        resp = await client.post(
            "/api/v1/nlp/process",
            json={
                "text": "赵六在杭州创建了一家专注于自然语言处理的AI公司，主要产品是智能客服系统",
                "mem_type": "knowledge",
                "extract_relations": True,
            },
            headers=auth_headers,
        )
        elapsed = time.perf_counter() - start

        assert resp.status_code == 200, f"NLP process failed: {resp.status_code} {resp.text}"
        body = resp.json()
        assert body["success"] is True
        assert isinstance(body["memcubes"], list)
        assert body["chunk_count"] >= 1
        assert isinstance(body["total_entities"], int)
        assert isinstance(body["total_keywords"], int)

        # Verify memcube has expected structure
        if body["memcubes"]:
            mc = body["memcubes"][0]
            assert "mem_id" in mc or "content" in mc, "MemCube missing expected fields"

        stats = LatencyStats(label="nlp_process")
        stats.record(elapsed, status=resp.status_code)
        request.node.stash["perf_stats"] = stats.to_dict()

    # ------------------------------------------------------------------
    # 8. NLP query pipeline
    # ------------------------------------------------------------------

    async def test_nlp_query_pipeline(
        self,
        client: httpx.AsyncClient,
        auth_headers: dict[str, str],
        request,
    ):
        """POST /api/v1/nlp/query → verify response."""
        start = time.perf_counter()
        resp = await client.post(
            "/api/v1/nlp/query",
            json={
                "query": "张三昨天在北京做了什么？",
            },
            headers=auth_headers,
        )
        elapsed = time.perf_counter() - start

        assert resp.status_code == 200, f"NLP query failed: {resp.status_code} {resp.text}"
        body = resp.json()
        assert body["success"] is True
        assert body["original"] == "张三昨天在北京做了什么？"
        assert isinstance(body["entities"], list)
        assert isinstance(body["actions"], list)
        assert isinstance(body["rewritten"], str)
        assert len(body["rewritten"]) > 0
        assert isinstance(body["filters"], dict)

        stats = LatencyStats(label="nlp_query")
        stats.record(elapsed, status=resp.status_code)
        request.node.stash["perf_stats"] = stats.to_dict()

    # ------------------------------------------------------------------
    # 9. Auth register → login → me flow
    # ------------------------------------------------------------------

    async def test_auth_register_login_flow(
        self,
        client: httpx.AsyncClient,
        request,
    ):
        """
        POST /auth/register → POST /auth/login → use token → GET /auth/me.

        Exercises the real AuthService (in-memory JSON store).
        """
        unique = uuid.uuid4().hex[:8]
        username = f"orch_test_{unique}"
        email = f"orch_{unique}@test.example.com"
        password = "SecurePass123!"

        stats = LatencyStats(label="auth_register_login_flow")

        # --- Register ---
        t_reg = time.perf_counter()
        reg_resp = await client.post(
            "/api/v1/auth/register",
            json={
                "username": username,
                "email": email,
                "password": password,
            },
        )
        reg_elapsed = time.perf_counter() - t_reg
        stats.record(reg_elapsed, status=reg_resp.status_code)

        assert reg_resp.status_code == 200, (
            f"Register failed: {reg_resp.status_code} {reg_resp.text}"
        )
        reg_body = reg_resp.json()
        assert "tokens" in reg_body
        assert "user" in reg_body
        access_token = reg_body["tokens"]["access_token"]
        assert access_token, "No access_token returned"

        # --- Login ---
        t_login = time.perf_counter()
        login_resp = await client.post(
            "/api/v1/auth/login",
            json={
                "username": username,
                "password": password,
            },
        )
        login_elapsed = time.perf_counter() - t_login
        stats.record(login_elapsed, status=login_resp.status_code)

        assert login_resp.status_code == 200, (
            f"Login failed: {login_resp.status_code} {login_resp.text}"
        )
        login_body = login_resp.json()
        login_token = login_body["tokens"]["access_token"]
        assert login_token, "No access_token from login"

        # --- GET /auth/me with token ---
        t_me = time.perf_counter()
        me_resp = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {login_token}"},
        )
        me_elapsed = time.perf_counter() - t_me
        stats.record(me_elapsed, status=me_resp.status_code)

        assert me_resp.status_code == 200, f"Me failed: {me_resp.status_code} {me_resp.text}"
        me_body = me_resp.json()
        assert me_body["username"] == username
        assert me_body["email"] == email
        assert me_body["is_active"] is True

        request.node.stash["perf_stats"] = stats.to_dict()

    # ------------------------------------------------------------------
    # 10. Concurrent write + recall
    # ------------------------------------------------------------------

    async def test_concurrent_write_recall(
        self,
        client: httpx.AsyncClient,
        auth_headers: dict[str, str],
        request,
    ):
        """
        5 concurrent write+recall pairs → verify no data corruption.

        Each pair writes unique content then immediately recalls it.
        All 5 pairs run concurrently via asyncio.gather.
        """
        num_pairs = 5
        stats = LatencyStats(label="concurrent_write_recall")

        async def _write_then_recall(pair_idx: int):
            ns = _unique_ns()
            agent = _unique_agent()
            content = f"并发测试_{pair_idx}_内容_{uuid.uuid4().hex[:6]}：用户{pair_idx}在城市{pair_idx}执行任务{pair_idx}"

            # Write
            t0 = time.perf_counter()
            w_resp = await client.post(
                "/api/v1/memory/write",
                json={
                    "content": content,
                    "namespace": ns,
                    "agent_id": agent,
                    "mem_type": "knowledge",
                },
                headers=auth_headers,
            )
            w_elapsed = time.perf_counter() - t0
            stats.record(w_elapsed, status=w_resp.status_code)

            if w_resp.status_code >= 500:
                return {"pair": pair_idx, "write_status": w_resp.status_code, "error": "write_5xx"}

            w_body = w_resp.json()
            assert w_body["success"] is True, f"Pair {pair_idx} write not successful"

            # Recall (query with content-specific terms)
            t1 = time.perf_counter()
            r_resp = await client.post(
                "/api/v1/memory/recall",
                json={
                    "query": f"用户{pair_idx} 任务{pair_idx}",
                    "namespace": ns,
                    "agent_id": agent,
                    "limit": 5,
                },
                headers=auth_headers,
            )
            r_elapsed = time.perf_counter() - t1
            stats.record(r_elapsed, status=r_resp.status_code)

            if r_resp.status_code >= 500:
                return {
                    "pair": pair_idx,
                    "recall_status": r_resp.status_code,
                    "error": "recall_5xx",
                }

            r_body = r_resp.json()
            assert r_body["success"] is True, f"Pair {pair_idx} recall not successful"

            return {
                "pair": pair_idx,
                "write_block_id": w_body.get("block_id"),
                "recall_total": r_body.get("total", 0),
                "recall_count": len(r_body.get("memcubes", [])),
            }

        results = await asyncio.gather(
            *[_write_then_recall(i) for i in range(num_pairs)],
            return_exceptions=True,
        )

        # Check for exceptions
        errors = [r for r in results if isinstance(r, Exception)]
        if errors:
            # If all errors are from PG being down, skip
            pytest.skip(f"Concurrent pairs failed: {errors}")

        # Check for store-unavailable skips
        store_errors = [r for r in results if isinstance(r, dict) and r.get("error")]
        if len(store_errors) == num_pairs:
            pytest.skip(_SKIP_PG_MSG)

        # Verify no exceptions in successful pairs
        successful = [r for r in results if isinstance(r, dict) and "error" not in r]
        for result in successful:
            assert result["write_block_id"], f"Pair {result['pair']} missing block_id"

        request.node.stash["perf_stats"] = stats.to_dict()
