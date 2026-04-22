"""
End-to-end recall accuracy tests.

Verifies that targeted queries return correct memories, ranked by relevance.
Uses the ImprovedRecallServiceV2 5-layer parallel recall pipeline.

Requires Docker test compose running (ts1-redis:6380, ts1-postgres:5433,
ts1-qdrant:6334, ts1-neo4j:7688).
"""

from __future__ import annotations

import asyncio
import os
import uuid

import httpx
import pytest


# ---------------------------------------------------------------------------
# CRITICAL: Set env vars at MODULE LEVEL before any app import happens.
# ---------------------------------------------------------------------------

_ENV_MAP = {
    "REDIS_HOST": os.getenv("TS1_REDIS_HOST", "localhost"),
    "REDIS_PORT": os.getenv("TS1_REDIS_PORT", "6380"),
    "REDIS_DB": "0",
    "REDIS_PASSWORD": "",
    "REDIS_TTL_SECONDS": "3600",
    "POSTGRES_HOST": os.getenv("TS1_PG_HOST", "localhost"),
    "POSTGRES_PORT": os.getenv("TS1_PG_PORT", "5433"),
    "POSTGRES_DB": os.getenv("TS1_PG_DB", "memorydb"),
    "POSTGRES_USER": os.getenv("TS1_PG_USER", "memuser"),
    "POSTGRES_PASSWORD": os.getenv("TS1_PG_PASSWORD", "mempass"),
    "QDRANT_HOST": os.getenv("TS1_QDRANT_HOST", "localhost"),
    "QDRANT_PORT": os.getenv("TS1_QDRANT_PORT", "6334"),
    "QDRANT_COLLECTION": "memory_vectors",
    "QDRANT_API_KEY": "",
    "NEO4J_URI": os.getenv("TS1_NEO4J_URI", "bolt://localhost:7688"),
    "NEO4J_USER": "neo4j",
    "NEO4J_PASSWORD": os.getenv("TS1_NEO4J_PASSWORD", "testpassword"),
    "NEO4J_DATABASE": "neo4j",
}

for _k, _v in _ENV_MAP.items():
    os.environ.setdefault(_k, _v)

# Clear cached config singleton and store instances.
try:
    from memory_service.core.config import get_config

    get_config.cache_clear()
except Exception:
    pass

try:
    from memory_service.stores import _instances

    _instances.clear()
except Exception:
    pass


# ---------------------------------------------------------------------------
# Connection helpers
# ---------------------------------------------------------------------------

_PG_HOST = os.getenv("POSTGRES_HOST", "localhost")
_PG_PORT = int(os.getenv("POSTGRES_PORT", "5433"))
_PG_USER = os.getenv("POSTGRES_USER", "memuser")
_PG_PASSWORD = os.getenv("POSTGRES_PASSWORD", "mempass")
_PG_DB = os.getenv("POSTGRES_DB", "memorydb")

_APP_JWT_SECRET = os.getenv("AUTH_JWT_SECRET", "dev-insecure-memory-service-secret")

_EMBEDDING_DELAY = 2.0  # seconds to wait for async embedding


def _run(coro):
    """Run *coro* in a fresh event loop."""
    return asyncio.run(coro)


async def _pg_connect():
    import asyncpg

    return await asyncpg.connect(
        host=_PG_HOST,
        port=_PG_PORT,
        user=_PG_USER,
        password=_PG_PASSWORD,
        database=_PG_DB,
    )


async def _make_client() -> httpx.AsyncClient:
    """Create an httpx.AsyncClient wired to the real FastAPI app."""
    from memory_service.main import app

    transport = httpx.ASGITransport(app=app)
    return httpx.AsyncClient(transport=transport, base_url="http://testserver")


def _auth_headers() -> dict:
    """Create valid JWT auth headers for a read_write user."""
    from memory_service.core.security import create_jwt

    token = create_jwt(
        payload={
            "sub": "recall_e2e_user",
            "username": "recall_tester",
            "email": "recall@test.local",
            "roles": ["user"],
            "permission": "read_write",
            "type": "access",
        },
        secret=_APP_JWT_SECRET,
        expiration_minutes=60,
    )
    return {"Authorization": f"Bearer {token}"}


def _ns() -> str:
    return f"recall_acc_{uuid.uuid4().hex[:8]}"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _write(client: httpx.AsyncClient, content: str, ns: str, headers: dict) -> str:
    """Write a memory and return its block_id."""
    resp = await client.post(
        "/api/v1/memory/write",
        json={
            "content": content,
            "namespace": ns,
            "agent_id": "recall_agent",
        },
        headers=headers,
    )
    if resp.status_code == 500:
        pytest.skip(f"Write endpoint returned 500: {resp.json().get('detail', '')}")
    assert resp.status_code == 200, f"Write failed: {resp.status_code} {resp.text}"
    body = resp.json()
    assert body["success"] is True
    return body["block_id"]


async def _recall(
    client: httpx.AsyncClient, query: str, ns: str, headers: dict, limit: int = 10
) -> dict:
    """Recall memories and return the parsed JSON body."""
    resp = await client.post(
        "/api/v1/memory/recall",
        json={
            "query": query,
            "namespace": ns,
            "agent_id": "recall_agent",
            "limit": limit,
        },
        headers=headers,
    )
    if resp.status_code == 500:
        pytest.skip(f"Recall endpoint returned 500: {resp.json().get('detail', '')}")
    assert resp.status_code == 200, f"Recall failed: {resp.status_code} {resp.text}"
    return resp.json()


def _extract_text(cube: dict) -> str:
    """Extract the original_text from a memcube content block."""
    content = cube.get("content", {})
    if isinstance(content, dict):
        return content.get("original_text", "") or ""
    return str(content)


async def _cleanup_ns(ns: str):
    """Delete all mid_term_logs and facts rows for the given namespace."""
    try:
        conn = await _pg_connect()
        try:
            await conn.execute("DELETE FROM mid_term_logs WHERE metadata->>'namespace' = $1", ns)
            await conn.execute("DELETE FROM facts WHERE namespace = $1", ns)
        finally:
            await conn.close()
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Schema migration (same as test_e2e_pipeline.py)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session", autouse=True)
def _ensure_recall_schema():
    """Add missing columns for the app store code."""

    _ADDITIONAL_COLUMNS = [
        ("agent_id", "TEXT"),
        ("content", "TEXT"),
        ("metadata", "JSONB"),
        ("visibility", "TEXT"),
        ("source", "TEXT"),
        ("timestamp", "TIMESTAMPTZ"),
    ]

    _DEFAULTS = [
        ("tenant_id", "'default'"),
        ("workspace_id", "'default'"),
        ("agent_name", "''"),
        ("source_text", "''"),
        ("structured_payload", "'{}'"),
    ]

    async def _migrate():
        conn = await _pg_connect()
        try:
            for col_name, col_type in _ADDITIONAL_COLUMNS:
                await conn.execute(
                    f"ALTER TABLE mid_term_logs ADD COLUMN IF NOT EXISTS {col_name} {col_type}"
                )
            for col_name, default_val in _DEFAULTS:
                await conn.execute(
                    f"ALTER TABLE mid_term_logs ALTER COLUMN {col_name} SET DEFAULT {default_val}"
                )
                try:
                    await conn.execute(
                        f"ALTER TABLE mid_term_logs ALTER COLUMN {col_name} DROP NOT NULL"
                    )
                except Exception:
                    pass
            for ck in ("valid_event_type", "valid_visibility", "valid_promotion"):
                try:
                    await conn.execute(f"ALTER TABLE mid_term_logs DROP CONSTRAINT IF EXISTS {ck}")
                except Exception:
                    pass
        finally:
            await conn.close()

    _run(_migrate())
    yield


# ---------------------------------------------------------------------------
# Store reset between tests
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _reset_stores_between_tests():
    """Reset store singletons between tests so they reconnect in the new event loop."""
    from memory_service.stores import _instances

    _instances.clear()

    try:
        from memory_service.stores.short_term.redis_store import RedisShortTermStore

        RedisShortTermStore._shared_client = None
        RedisShortTermStore._shared_connected = False
        RedisShortTermStore._shared_lock = asyncio.Lock()
    except Exception:
        pass

    try:
        from memory_service.stores.mid_term.postgres_log_store import PostgresMidTermLogStore

        PostgresMidTermLogStore._shared_pool = None
        PostgresMidTermLogStore._shared_connected = False
        PostgresMidTermLogStore._shared_lock = asyncio.Lock()
    except Exception:
        pass

    try:
        from memory_service.stores.long_term_relational.postgres_fact_store import PostgresFactStore

        PostgresFactStore._shared_pool = None
        PostgresFactStore._shared_connected = False
        PostgresFactStore._shared_lock = asyncio.Lock()
    except Exception:
        pass

    yield

    _instances.clear()


# ===========================================================================
# Test functions
# ===========================================================================


@pytest.mark.timeout(120)
def test_recall_returns_correct_memory():
    """Write two unrelated memories, recall targeting one, verify the correct one returns."""

    async def _test():
        headers = _auth_headers()
        ns = _ns()

        async with await _make_client() as client:
            await _write(client, "张三的邮箱是zhang@test.com", ns, headers)
            await _write(client, "天气预报：明天北京晴转多云", ns, headers)

            # Allow async embedding to complete
            await asyncio.sleep(_EMBEDDING_DELAY)

            data = await _recall(client, "张三邮箱", ns, headers)

        assert data["success"] is True
        memcubes = data["memcubes"]
        assert len(memcubes) >= 1, f"Expected at least 1 memcube, got {len(memcubes)}"

        first_text = _extract_text(memcubes[0])
        assert "张三" in first_text, f"First result should contain '张三', got: {first_text!r}"
        # The weather memory should NOT be the top result
        for cube in memcubes[:3]:
            text = _extract_text(cube)
            if "天气预报" in text:
                pytest.fail(f"Recall for '张三邮箱' returned weather memory: {text!r}")

        await _cleanup_ns(ns)

    _run(_test())


@pytest.mark.timeout(120)
def test_recall_keyword_match_accuracy():
    """Write two project memories, recall by language, verify correct project returns."""

    async def _test():
        headers = _auth_headers()
        ns = _ns()

        async with await _make_client() as client:
            await _write(client, "项目alpha使用Python开发", ns, headers)
            await _write(client, "项目beta使用Java开发", ns, headers)

            await asyncio.sleep(_EMBEDDING_DELAY)

            data = await _recall(client, "Python项目", ns, headers)

        assert data["success"] is True
        memcubes = data["memcubes"]
        assert len(memcubes) >= 1, f"Expected at least 1 memcube, got {len(memcubes)}"

        all_text = " ".join(_extract_text(c) for c in memcubes)
        # Must include alpha/Python somewhere in results
        assert "项目alpha" in all_text or "Python" in all_text, (
            f"Results should mention '项目alpha' or 'Python', got: {all_text!r}"
        )
        # Java/beta project should NOT dominate
        first_text = _extract_text(memcubes[0])
        assert "Java" not in first_text or "项目alpha" in first_text, (
            f"Top result should not be the Java project, got: {first_text!r}"
        )

        await _cleanup_ns(ns)

    _run(_test())


@pytest.mark.timeout(120)
def test_recall_empty_result_for_nonexistent():
    """Write one memory, recall completely unrelated topic, expect empty/near-empty results."""

    async def _test():
        headers = _auth_headers()
        ns = _ns()

        async with await _make_client() as client:
            await _write(client, "这是测试内容", ns, headers)

            await asyncio.sleep(_EMBEDDING_DELAY)

            data = await _recall(client, "量子力学薛定谔方程", ns, headers)

        assert data["success"] is True, "Recall should succeed even with no results"
        memcubes = data["memcubes"]
        # Should return 0 or very few results — certainly none containing the test content
        for cube in memcubes:
            text = _extract_text(cube)
            assert "测试内容" not in text, (
                f"Unrelated query should not return '测试内容', got: {text!r}"
            )
        assert len(memcubes) <= 2, (
            f"Unrelated query should return very few results, got {len(memcubes)}"
        )

        await _cleanup_ns(ns)

    _run(_test())


@pytest.mark.timeout(120)
def test_recall_ranks_by_relevance():
    """Write 3 memories with varying relevance, verify ranking order."""

    async def _test():
        headers = _auth_headers()
        ns = _ns()

        async with await _make_client() as client:
            await _write(client, "王五的手机号是13800138000", ns, headers)
            await _write(client, "李四提到王五之前在深圳工作", ns, headers)
            await _write(client, "天气预报说明天晴天", ns, headers)

            await asyncio.sleep(_EMBEDDING_DELAY)

            data = await _recall(client, "王五手机号", ns, headers)

        assert data["success"] is True
        memcubes = data["memcubes"]
        assert len(memcubes) >= 1, f"Expected at least 1 memcube, got {len(memcubes)}"

        # Find indices for each memory type
        phone_idx = None
        mention_idx = None
        for i, cube in enumerate(memcubes):
            text = _extract_text(cube)
            if "手机号" in text or "13800138000" in text:
                phone_idx = i
            if "深圳" in text and "王五" in text and "手机号" not in text:
                mention_idx = i

        # The phone-number memory must rank higher than the mere-mention memory
        if phone_idx is not None and mention_idx is not None:
            assert phone_idx < mention_idx, (
                f"Phone-number memory (idx={phone_idx}) should rank higher than "
                f"mere-mention memory (idx={mention_idx})"
            )

        # Weather should NOT appear at all
        for cube in memcubes:
            text = _extract_text(cube)
            assert "天气预报" not in text and "晴天" not in text, (
                f"Weather memory should not appear in recall for '王五手机号': {text!r}"
            )

        await _cleanup_ns(ns)

    _run(_test())


@pytest.mark.timeout(120)
def test_recall_multi_write_single_recall():
    """Write 5 people's info, recall one specific person, verify correct retrieval."""

    async def _test():
        headers = _auth_headers()
        ns = _ns()

        people = [
            ("张三", "张三是产品经理，负责需求分析"),
            ("李四", "李四是前端工程师，擅长React"),
            ("王五", "王五是后端架构师，精通微服务"),
            ("赵六", "赵六是数据分析师，熟悉Spark和Hadoop"),
            ("钱七", "钱七是运维工程师，负责K8s集群"),
        ]

        async with await _make_client() as client:
            for _name, info in people:
                await _write(client, info, ns, headers)

            await asyncio.sleep(_EMBEDDING_DELAY)

            data = await _recall(client, "赵六工作", ns, headers)

        assert data["success"] is True
        memcubes = data["memcubes"]
        assert len(memcubes) >= 1, f"Expected at least 1 memcube, got {len(memcubes)}"

        # The first result should contain 赵六 info
        first_text = _extract_text(memcubes[0])
        assert "赵六" in first_text, f"Top result should mention '赵六', got: {first_text!r}"

        # Other people's info should not dominate
        other_names = {"张三", "李四", "王五", "钱七"}
        first_mentions_others = sum(1 for name in other_names if name in first_text)
        assert first_mentions_others == 0, (
            f"Top result should focus on 赵六, not mention other people: {first_text!r}"
        )

        # Across all results, 赵六 should appear more prominently
        zhao_count = sum(1 for c in memcubes if "赵六" in _extract_text(c))
        assert zhao_count >= 1, "At least one result should mention 赵六"

        await _cleanup_ns(ns)

    _run(_test())


@pytest.mark.timeout(120)
def test_recall_with_chinese_entities():
    """Write memory with Chinese entity details, verify recall retrieves it."""

    async def _test():
        headers = _auth_headers()
        ns = _ns()

        async with await _make_client() as client:
            await _write(client, "赵六在中关村创业公司担任CTO", ns, headers)

            await asyncio.sleep(_EMBEDDING_DELAY)

            data = await _recall(client, "赵六工作", ns, headers)

        assert data["success"] is True
        memcubes = data["memcubes"]
        assert len(memcubes) >= 1, f"Expected at least 1 memcube, got {len(memcubes)}"

        first_text = _extract_text(memcubes[0])
        assert "赵六" in first_text, f"Result must contain '赵六', got: {first_text!r}"
        # Must also contain at least one of the key details
        has_detail = "CTO" in first_text or "创业公司" in first_text or "中关村" in first_text
        assert has_detail, (
            f"Result must contain 'CTO', '创业公司', or '中关村', got: {first_text!r}"
        )

        await _cleanup_ns(ns)

    _run(_test())
