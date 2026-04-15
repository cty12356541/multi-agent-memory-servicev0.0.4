#!/usr/bin/env python3
"""
Shared Postgres / Qdrant / Neo4j evidence helpers for benchmark scripts.

Used by run_hetero_3db_autotest.py, run_deep_crud_memory_benchmark.py, run_mega_crud_benchmark.py.
"""
from __future__ import annotations

import asyncio
import json
import os
from typing import Any, Dict


def default_postgres_conf() -> Dict[str, Any]:
    return {
        "host": os.environ.get("POSTGRES_HOST", "localhost"),
        "port": int(os.environ.get("POSTGRES_PORT", "5432")),
        "database": os.environ.get("POSTGRES_DB", "memory_service"),
        "user": os.environ.get("POSTGRES_USER", "postgres"),
        "password": os.environ.get("POSTGRES_PASSWORD", "postgres"),
    }


def default_qdrant_conf() -> Dict[str, Any]:
    return {
        "host": os.environ.get("QDRANT_HOST", "localhost"),
        "port": int(os.environ.get("QDRANT_PORT", "6333")),
        "collection": os.environ.get("QDRANT_COLLECTION", "memory_vectors"),
    }


def default_neo4j_conf() -> Dict[str, Any]:
    return {
        "uri": os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
        "user": os.environ.get("NEO4J_USER", "neo4j"),
        "password": os.environ.get("NEO4J_PASSWORD", "password"),
        "database": os.environ.get("NEO4J_DATABASE", "neo4j"),
    }


async def postgres_evidence(run_id: str, pg_conf: Dict[str, Any]) -> Dict[str, Any]:
    try:
        import asyncpg  # type: ignore
    except Exception as e:
        return {"ok": False, "error": f"asyncpg import failed: {e}"}
    try:
        conn = await asyncpg.connect(
            host=pg_conf["host"],
            port=int(pg_conf["port"]),
            database=pg_conf["database"],
            user=pg_conf["user"],
            password=pg_conf["password"],
        )
    except Exception as e:
        return {"ok": False, "error": f"postgres connect failed: {e}"}
    try:
        mid = await conn.fetchval(
            "SELECT count(*) FROM mid_term_logs WHERE source_text ILIKE $1",
            f"%{run_id}%",
        )
        rel = await conn.fetchval(
            "SELECT count(*) FROM long_term_relational_facts WHERE content ILIKE $1 OR CAST(value AS text) ILIKE $1",
            f"%{run_id}%",
        )
        return {
            "ok": (int(mid or 0) > 0 and int(rel or 0) > 0),
            "mid_term_hits": int(mid or 0),
            "relational_hits": int(rel or 0),
        }
    finally:
        await conn.close()


def qdrant_evidence(run_id: str, host: str, port: int, collection: str) -> Dict[str, Any]:
    import requests

    try:
        url = f"http://{host}:{port}/collections/{collection}/points/scroll"
        seen = 0
        hits = 0
        offset = None
        while True:
            payload: Dict[str, Any] = {"limit": 256, "with_payload": True}
            if offset is not None:
                payload["offset"] = offset
            r = requests.post(url, json=payload, timeout=20)
            if r.status_code != 200:
                return {"ok": False, "error": f"qdrant scroll http {r.status_code}"}
            result = r.json().get("result", {})
            pts = result.get("points", []) or []
            for pt in pts:
                seen += 1
                pl = pt.get("payload") or {}
                text = json.dumps(pl, ensure_ascii=False)
                if run_id in text:
                    hits += 1
            offset = result.get("next_page_offset")
            if not pts or offset is None:
                break
        return {"ok": hits > 0, "hits": hits, "points_scanned": seen}
    except Exception as e:
        return {"ok": False, "error": f"qdrant check failed: {e}"}


def neo4j_evidence(run_id: str, uri: str, user: str, password: str, database: str) -> Dict[str, Any]:
    try:
        from neo4j import GraphDatabase  # type: ignore
    except Exception as e:
        return {"ok": False, "error": f"neo4j driver import failed: {e}"}
    try:
        driver = GraphDatabase.driver(uri, auth=(user, password))
        q = (
            "MATCH (e:MemoryEntity) "
            "WHERE e.name CONTAINS $rid OR e.entity_id CONTAINS $rid OR e.properties_json CONTAINS $rid "
            "RETURN count(e) AS c"
        )
        with driver.session(database=database) as s:
            c = s.run(q, {"rid": run_id}).single()["c"]
        driver.close()
        return {"ok": int(c or 0) > 0, "entity_hits": int(c or 0)}
    except Exception as e:
        return {"ok": False, "error": f"neo4j check failed: {e}"}


def three_store_evidence(run_id: str) -> Dict[str, Any]:
    """Run Postgres (async), Qdrant, Neo4j checks with environment defaults."""
    pg = default_postgres_conf()
    qd = default_qdrant_conf()
    nj = default_neo4j_conf()
    checks: Dict[str, Any] = {}
    checks["postgres"] = asyncio.run(postgres_evidence(run_id, pg))
    checks["qdrant"] = qdrant_evidence(run_id, qd["host"], qd["port"], qd["collection"])
    checks["neo4j"] = neo4j_evidence(run_id, nj["uri"], nj["user"], nj["password"], nj["database"])
    return checks
