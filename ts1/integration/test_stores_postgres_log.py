"""Integration tests for PostgreSQL mid-term log store backend.

Uses the ts1/conftest.py ``pg_pool`` session-scoped fixture to validate
connectivity, then creates per-test asyncpg connections for isolation.

Tests operate against the **actual** ``mid_term_logs`` table schema defined
in ``migrations/postgres/001_mid_term_logs.sql``.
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

PREFIX = "ts1_test_log"


def _evt_id() -> str:
    return f"{PREFIX}_{uuid.uuid4().hex[:10]}"


def _run(coro):
    """Run *coro* in a fresh event loop (isolated from pg_pool's loop)."""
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


# ---------------------------------------------------------------------------
# Valid enum values from the CHECK constraints
# ---------------------------------------------------------------------------

_EVENT_TYPES = [
    "goal_received", "plan_created", "tool_called", "tool_result_summarized",
    "memory_recall_hit", "decision_made", "task_completed", "task_failed",
    "handoff_to_agent", "shared_context_written", "knowledge_promoted",
]
_VISIBILITY_SCOPES = ["private", "team", "global"]
_PROMOTION_STATUSES = ["not_promoted", "promoted", "skip_promotion"]


async def _insert_event(conn, **overrides):
    """Insert a single mid_term_logs row with sensible defaults."""
    event_id = overrides.pop("event_id", _evt_id())
    row = {
        "event_id": event_id,
        "tenant_id": overrides.pop("tenant_id", "ts1"),
        "workspace_id": overrides.pop("workspace_id", "ws1"),
        "agent_name": overrides.pop("agent_name", "test-agent"),
        "team_id": overrides.pop("team_id", None),
        "session_id": overrides.pop("session_id", None),
        "task_id": overrides.pop("task_id", f"task-{uuid.uuid4().hex[:6]}"),
        "event_type": overrides.pop("event_type", "goal_received"),
        "importance_score": overrides.pop("importance_score", 0.5),
        "visibility_scope": overrides.pop("visibility_scope", "private"),
        "promotion_status": overrides.pop("promotion_status", "not_promoted"),
        "source_text": overrides.pop("source_text", "test event"),
        "structured_payload": overrides.pop("structured_payload", json.dumps({"key": "val"})),
        "caused_by": overrides.pop("caused_by", None),
    }
    await conn.execute(
        """
        INSERT INTO mid_term_logs (
            event_id, tenant_id, workspace_id, agent_name,
            team_id, session_id, task_id,
            event_type, importance_score, visibility_scope, promotion_status,
            source_text, structured_payload, caused_by
        ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14)
        """,
        row["event_id"], row["tenant_id"], row["workspace_id"],
        row["agent_name"], row["team_id"], row["session_id"],
        row["task_id"], row["event_type"], row["importance_score"],
        row["visibility_scope"], row["promotion_status"],
        row["source_text"], row["structured_payload"], row["caused_by"],
    )
    return row


async def _delete_by_prefix(conn, prefix: str):
    """Delete all rows whose event_id starts with *prefix*."""
    await conn.execute(
        "DELETE FROM mid_term_logs WHERE event_id LIKE $1",
        f"{prefix}%",
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestMidTermLogCRUD:
    """Full CRUD cycle against mid_term_logs."""

    def test_insert_and_query(self, pg_pool):
        """Insert event → query by task_id → verify round-trip."""

        async def _test():
            conn = await _connect()
            try:
                task_id = f"ts1-task-{uuid.uuid4().hex[:6]}"
                row = await _insert_event(conn, task_id=task_id, event_type="goal_received")

                records = await conn.fetch(
                    "SELECT * FROM mid_term_logs WHERE task_id = $1",
                    task_id,
                )
                assert len(records) >= 1
                r = records[0]
                assert r["event_id"] == row["event_id"]
                assert r["agent_name"] == "test-agent"
                assert r["event_type"] == "goal_received"
            finally:
                await _delete_by_prefix(conn, PREFIX)
                await conn.close()

        _run(_test())

    def test_get_by_event_id(self, pg_pool):
        """Fetch a single row by event_id."""

        async def _test():
            conn = await _connect()
            try:
                eid = _evt_id()
                await _insert_event(conn, event_id=eid, source_text="fetch-me")

                row = await conn.fetchrow(
                    "SELECT * FROM mid_term_logs WHERE event_id = $1", eid
                )
                assert row is not None
                assert row["source_text"] == "fetch-me"
            finally:
                await _delete_by_prefix(conn, PREFIX)
                await conn.close()

        _run(_test())

    def test_update_promotion_status(self, pg_pool):
        """UPDATE promotion_status and verify the change."""

        async def _test():
            conn = await _connect()
            try:
                eid = _evt_id()
                await _insert_event(conn, event_id=eid, promotion_status="not_promoted")

                result = await conn.execute(
                    "UPDATE mid_term_logs SET promotion_status = $1 WHERE event_id = $2",
                    "promoted", eid,
                )
                assert result == "UPDATE 1"

                row = await conn.fetchrow(
                    "SELECT promotion_status FROM mid_term_logs WHERE event_id = $1", eid
                )
                assert row["promotion_status"] == "promoted"
            finally:
                await _delete_by_prefix(conn, PREFIX)
                await conn.close()

        _run(_test())

    def test_delete_by_id(self, pg_pool):
        """DELETE a row and confirm it is gone."""

        async def _test():
            conn = await _connect()
            try:
                eid = _evt_id()
                await _insert_event(conn, event_id=eid)

                result = await conn.execute(
                    "DELETE FROM mid_term_logs WHERE event_id = $1", eid
                )
                assert result == "DELETE 1"

                row = await conn.fetchrow(
                    "SELECT 1 FROM mid_term_logs WHERE event_id = $1", eid
                )
                assert row is None
            finally:
                await _delete_by_prefix(conn, PREFIX)
                await conn.close()

        _run(_test())

    def test_query_by_event_type(self, pg_pool):
        """Filter by event_type returns matching rows only."""

        async def _test():
            conn = await _connect()
            try:
                task_id = f"ts1-task-{uuid.uuid4().hex[:6]}"
                await _insert_event(conn, task_id=task_id, event_type="tool_called")
                await _insert_event(conn, task_id=task_id, event_type="decision_made")

                rows = await conn.fetch(
                    "SELECT * FROM mid_term_logs WHERE task_id = $1 AND event_type = $2",
                    task_id, "tool_called",
                )
                assert len(rows) == 1
                assert rows[0]["event_type"] == "tool_called"
            finally:
                await _delete_by_prefix(conn, PREFIX)
                await conn.close()

        _run(_test())

    def test_query_by_visibility(self, pg_pool):
        """Filter by visibility_scope."""

        async def _test():
            conn = await _connect()
            try:
                eid = _evt_id()
                await _insert_event(conn, event_id=eid, visibility_scope="team")

                row = await conn.fetchrow(
                    "SELECT * FROM mid_term_logs WHERE event_id = $1 AND visibility_scope = $2",
                    eid, "team",
                )
                assert row is not None
                assert row["visibility_scope"] == "team"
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
                    "SELECT * FROM mid_term_logs WHERE event_id = $1",
                    "ts1_test_nonexistent_0000000000",
                )
                assert len(rows) == 0
            finally:
                await conn.close()

        _run(_test())

    def test_pagination(self, pg_pool):
        """Insert multiple events → paginate with LIMIT/OFFSET."""

        async def _test():
            conn = await _connect()
            try:
                task_id = f"ts1-page-{uuid.uuid4().hex[:6]}"
                for i in range(5):
                    await _insert_event(conn, task_id=task_id, source_text=f"item-{i}")

                # Page 1
                page1 = await conn.fetch(
                    "SELECT * FROM mid_term_logs WHERE task_id = $1 ORDER BY created_at LIMIT 2 OFFSET 0",
                    task_id,
                )
                assert len(page1) == 2

                # Page 2
                page2 = await conn.fetch(
                    "SELECT * FROM mid_term_logs WHERE task_id = $1 ORDER BY created_at LIMIT 2 OFFSET 2",
                    task_id,
                )
                assert len(page2) == 2

                # No overlap
                ids1 = {r["event_id"] for r in page1}
                ids2 = {r["event_id"] for r in page2}
                assert ids1.isdisjoint(ids2)
            finally:
                await _delete_by_prefix(conn, PREFIX)
                await conn.close()

        _run(_test())

    def test_count_with_filter(self, pg_pool):
        """COUNT(*) with filter returns correct number."""

        async def _test():
            conn = await _connect()
            try:
                task_id = f"ts1-cnt-{uuid.uuid4().hex[:6]}"
                for _ in range(3):
                    await _insert_event(conn, task_id=task_id)

                count = await conn.fetchval(
                    "SELECT COUNT(*) FROM mid_term_logs WHERE task_id = $1",
                    task_id,
                )
                assert count == 3
            finally:
                await _delete_by_prefix(conn, PREFIX)
                await conn.close()

        _run(_test())

    def test_importance_score_filter(self, pg_pool):
        """Filter by importance_score range."""

        async def _test():
            conn = await _connect()
            try:
                eid = _evt_id()
                await _insert_event(conn, event_id=eid, importance_score=0.9)

                row = await conn.fetchrow(
                    "SELECT * FROM mid_term_logs WHERE event_id = $1 AND importance_score >= 0.8",
                    eid,
                )
                assert row is not None

                row2 = await conn.fetchrow(
                    "SELECT * FROM mid_term_logs WHERE event_id = $1 AND importance_score >= 0.95",
                    eid,
                )
                assert row2 is None
            finally:
                await _delete_by_prefix(conn, PREFIX)
                await conn.close()

        _run(_test())
