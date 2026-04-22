"""Integration tests for PostgreSQL relational facts store backend.

Uses the ts1/conftest.py ``pg_pool`` session-scoped fixture to validate
connectivity, then creates per-test asyncpg connections for isolation.

Tests operate against the **actual** ``relational_facts`` table schema defined
in ``migrations/postgres/002a_relational_facts.sql``.
"""

from __future__ import annotations

import asyncio
import json
import os
import uuid


# ---------------------------------------------------------------------------
# Connection helpers
# ---------------------------------------------------------------------------

_PG_HOST = os.getenv("TS1_PG_HOST", "localhost")
_PG_PORT = int(os.getenv("TS1_PG_PORT", "5433"))
_PG_USER = os.getenv("TS1_PG_USER", "memuser")
_PG_PASSWORD = os.getenv("TS1_PG_PASSWORD", "mempass")
_PG_DB = os.getenv("TS1_PG_DB", "memorydb")

PREFIX = "ts1_test_fact"


def _fact_id() -> str:
    return f"{PREFIX}_{uuid.uuid4().hex[:10]}"


def _run(coro):
    return asyncio.run(coro)


async def _connect():
    import asyncpg

    return await asyncpg.connect(
        host=_PG_HOST,
        port=_PG_PORT,
        user=_PG_USER,
        password=_PG_PASSWORD,
        database=_PG_DB,
    )


async def _insert_fact(conn, **overrides):
    """Insert a single relational_facts row with sensible defaults."""
    fid = overrides.pop("fact_id", _fact_id())
    row = {
        "fact_id": fid,
        "tenant_id": overrides.pop("tenant_id", "ts1"),
        "workspace_id": overrides.pop("workspace_id", "ws1"),
        "entity_id": overrides.pop("entity_id", f"entity-{uuid.uuid4().hex[:6]}"),
        "attribute": overrides.pop("attribute", "status"),
        "value": overrides.pop("value", json.dumps({"v": "active"})),
        "version": overrides.pop("version", 1),
        "is_active": overrides.pop("is_active", True),
        "invalidated_at": overrides.pop("invalidated_at", None),
        "conflict_reason": overrides.pop("conflict_reason", None),
        "namespace": overrides.pop("namespace", "ts1:test"),
        "source": overrides.pop("source", "test"),
        "source_refs": overrides.pop("source_refs", None),
        "confidence": overrides.pop("confidence", 1.0),
    }
    await conn.execute(
        """
        INSERT INTO relational_facts (
            fact_id, tenant_id, workspace_id, entity_id, attribute,
            value, version, is_active, invalidated_at, conflict_reason,
            namespace, source, source_refs, confidence
        ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14)
        """,
        row["fact_id"], row["tenant_id"], row["workspace_id"],
        row["entity_id"], row["attribute"], row["value"],
        row["version"], row["is_active"], row["invalidated_at"],
        row["conflict_reason"], row["namespace"], row["source"],
        row["source_refs"], row["confidence"],
    )
    return row


async def _delete_by_prefix(conn, prefix: str):
    await conn.execute(
        "DELETE FROM relational_facts WHERE fact_id LIKE $1",
        f"{prefix}%",
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestRelationalFactCRUD:
    """Full CRUD cycle against relational_facts."""

    def test_insert_and_query(self, pg_pool):
        """Insert fact → query by entity_id → verify round-trip."""

        async def _test():
            conn = await _connect()
            try:
                entity_id = f"ts1-ent-{uuid.uuid4().hex[:6]}"
                row = await _insert_fact(
                    conn, entity_id=entity_id, attribute="role", value=json.dumps({"v": "admin"})
                )

                records = await conn.fetch(
                    "SELECT * FROM relational_facts WHERE entity_id = $1",
                    entity_id,
                )
                assert len(records) >= 1
                r = records[0]
                assert r["fact_id"] == row["fact_id"]
                assert r["attribute"] == "role"
                assert json.loads(r["value"])["v"] == "admin"
            finally:
                await _delete_by_prefix(conn, PREFIX)
                await conn.close()

        _run(_test())

    def test_get_by_id(self, pg_pool):
        """Fetch a single fact by fact_id."""

        async def _test():
            conn = await _connect()
            try:
                fid = _fact_id()
                await _insert_fact(conn, fact_id=fid, attribute="env")

                row = await conn.fetchrow(
                    "SELECT * FROM relational_facts WHERE fact_id = $1", fid
                )
                assert row is not None
                assert row["attribute"] == "env"
            finally:
                await _delete_by_prefix(conn, PREFIX)
                await conn.close()

        _run(_test())

    def test_update_fact(self, pg_pool):
        """UPDATE attribute and confidence on an existing fact."""

        async def _test():
            conn = await _connect()
            try:
                fid = _fact_id()
                await _insert_fact(
                    conn, fact_id=fid, attribute="status",
                    value=json.dumps({"v": "pending"}), confidence=0.5,
                )

                result = await conn.execute(
                    """
                    UPDATE relational_facts
                    SET attribute = $1, confidence = $2, value = $3
                    WHERE fact_id = $4
                    """,
                    "state", 0.95, json.dumps({"v": "completed"}), fid,
                )
                assert result == "UPDATE 1"

                row = await conn.fetchrow(
                    "SELECT attribute, confidence, value FROM relational_facts WHERE fact_id = $1",
                    fid,
                )
                assert row["attribute"] == "state"
                assert row["confidence"] == 0.95
                assert json.loads(row["value"])["v"] == "completed"
            finally:
                await _delete_by_prefix(conn, PREFIX)
                await conn.close()

        _run(_test())

    def test_delete_fact(self, pg_pool):
        """DELETE a fact and confirm it is gone."""

        async def _test():
            conn = await _connect()
            try:
                fid = _fact_id()
                await _insert_fact(conn, fact_id=fid)

                result = await conn.execute(
                    "DELETE FROM relational_facts WHERE fact_id = $1", fid
                )
                assert result == "DELETE 1"

                row = await conn.fetchrow(
                    "SELECT 1 FROM relational_facts WHERE fact_id = $1", fid
                )
                assert row is None
            finally:
                await _delete_by_prefix(conn, PREFIX)
                await conn.close()

        _run(_test())

    def test_query_by_namespace(self, pg_pool):
        """Filter facts by namespace column."""

        async def _test():
            conn = await _connect()
            try:
                ns = f"ts1:ns:{uuid.uuid4().hex[:6]}"
                fid = _fact_id()
                await _insert_fact(conn, fact_id=fid, namespace=ns)

                rows = await conn.fetch(
                    "SELECT * FROM relational_facts WHERE namespace = $1", ns
                )
                assert len(rows) >= 1
                assert rows[0]["namespace"] == ns
            finally:
                await _delete_by_prefix(conn, PREFIX)
                await conn.close()

        _run(_test())

    def test_query_empty_result(self, pg_pool):
        """Query with non-existent filter returns empty set."""

        async def _test():
            conn = await _connect()
            try:
                rows = await conn.fetch(
                    "SELECT * FROM relational_facts WHERE fact_id = $1",
                    "ts1_test_fact_nonexistent_000000",
                )
                assert len(rows) == 0
            finally:
                await conn.close()

        _run(_test())

    def test_is_active_flag(self, pg_pool):
        """Set is_active = false to soft-delete a fact."""

        async def _test():
            conn = await _connect()
            try:
                fid = _fact_id()
                await _insert_fact(conn, fact_id=fid, is_active=True)

                await conn.execute(
                    "UPDATE relational_facts SET is_active = false WHERE fact_id = $1", fid
                )

                row = await conn.fetchrow(
                    "SELECT is_active FROM relational_facts WHERE fact_id = $1", fid
                )
                assert row["is_active"] is False
            finally:
                await _delete_by_prefix(conn, PREFIX)
                await conn.close()

        _run(_test())

    def test_confidence_range(self, pg_pool):
        """Filter by confidence range."""

        async def _test():
            conn = await _connect()
            try:
                fid = _fact_id()
                await _insert_fact(conn, fact_id=fid, confidence=0.85)

                row = await conn.fetchrow(
                    "SELECT * FROM relational_facts WHERE fact_id = $1 AND confidence >= 0.8",
                    fid,
                )
                assert row is not None

                row2 = await conn.fetchrow(
                    "SELECT * FROM relational_facts WHERE fact_id = $1 AND confidence >= 0.9",
                    fid,
                )
                assert row2 is None
            finally:
                await _delete_by_prefix(conn, PREFIX)
                await conn.close()

        _run(_test())

    def test_query_by_entity_and_attribute(self, pg_pool):
        """Composite filter on entity_id + attribute (indexed)."""

        async def _test():
            conn = await _connect()
            try:
                eid = f"ts1-ea-{uuid.uuid4().hex[:6]}"
                await _insert_fact(conn, entity_id=eid, attribute="color", value=json.dumps({"v": "blue"}))
                await _insert_fact(conn, entity_id=eid, attribute="size", value=json.dumps({"v": "large"}))

                rows = await conn.fetch(
                    "SELECT * FROM relational_facts WHERE entity_id = $1 AND attribute = $2",
                    eid, "color",
                )
                assert len(rows) == 1
                assert json.loads(rows[0]["value"])["v"] == "blue"
            finally:
                await _delete_by_prefix(conn, PREFIX)
                await conn.close()

        _run(_test())

    def test_count_with_filter(self, pg_pool):
        """COUNT(*) with filter returns correct number."""

        async def _test():
            conn = await _connect()
            try:
                ns = f"ts1:cnt:{uuid.uuid4().hex[:6]}"
                for _ in range(4):
                    await _insert_fact(conn, namespace=ns)

                count = await conn.fetchval(
                    "SELECT COUNT(*) FROM relational_facts WHERE namespace = $1",
                    ns,
                )
                assert count == 4
            finally:
                await _delete_by_prefix(conn, PREFIX)
                await conn.close()

        _run(_test())
