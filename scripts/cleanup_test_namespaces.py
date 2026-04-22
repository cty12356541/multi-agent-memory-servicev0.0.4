"""
清理自动化测试在基础设施中遗留的命名空间数据。

默认仅统计（dry-run）；加 --apply 才真正删除。

用法:
  python scripts/cleanup_test_namespaces.py
  python scripts/cleanup_test_namespaces.py --apply
  python scripts/cleanup_test_namespaces.py --apply --prefix "oldbench/"

环境变量（与运行中的服务一致；默认对齐 ts1 Docker）:
  POSTGRES_* / REDIS_* / QDRANT_* / NEO4J_*
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
from pathlib import Path
from typing import List, Sequence, Tuple

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
sys.stderr.reconfigure(encoding="utf-8", line_buffering=True)


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


# SQL LIKE 风格配置（仅取 % 前的「前缀」参与匹配，避免 LIKE 下划线通配问题）
DEFAULT_NS_LIKE_PATTERNS: Tuple[str, ...] = (
    "timing-%",
    "massive-tdd-%",
    "test_tenant/%",
    "perf_%",
    "perf/%",
    "t1/ws1/%",
    "ns_a/%",
    "ns_b/%",
    "e2e_conc_ns%",
    "iso_a/%",
    "tenant_a/%",
    "tenant_b/%",
    "admin_test_ns/%",
    "priv_b/%",
    "ts1_test%",
    "ts1-task-%",
)


def prefixes_from_patterns(patterns: Sequence[str]) -> List[str]:
    seen: set[str] = set()
    out: List[str] = []
    for p in patterns:
        if not p:
            continue
        pre = p.split("%")[0]
        if pre and pre not in seen:
            seen.add(pre)
            out.append(pre)
    return sorted(out, key=len, reverse=True)


def ns_matches_prefixes(namespace: str | None, prefixes: Sequence[str]) -> bool:
    if not namespace or not isinstance(namespace, str):
        return False
    return any(namespace.startswith(p) for p in prefixes)


def _pg_regex(prefixes: Sequence[str]) -> str:
    """PostgreSQL ~ 运算符用的锚定前缀正则。"""
    if not prefixes:
        return "^$"
    escaped = "|".join(re.escape(p) for p in prefixes)
    return f"^({escaped})"


async def _pg_cleanup(regex: str, apply: bool) -> Tuple[int, int]:
    import asyncpg

    host = _env("POSTGRES_HOST", "localhost")
    port = int(_env("POSTGRES_PORT", "5433"))
    database = _env("POSTGRES_DB", "memorydb")
    user = _env("POSTGRES_USER", "memuser")
    password = _env("POSTGRES_PASSWORD", "mempass")

    conn = await asyncpg.connect(
        host=host, port=port, database=database, user=user, password=password
    )
    try:
        cnt_facts = await conn.fetchval(
            """
            SELECT COUNT(*) FROM facts
            WHERE namespace IS NOT NULL AND namespace ~ $1
            """,
            regex,
        )
        cnt_logs = await conn.fetchval(
            """
            SELECT COUNT(*) FROM mid_term_logs
            WHERE metadata IS NOT NULL
              AND (metadata::jsonb ->> 'namespace') IS NOT NULL
              AND (metadata::jsonb ->> 'namespace') ~ $1
            """,
            regex,
        )

        print(f"  PostgreSQL  facts (匹配):        {cnt_facts}")
        print(f"  PostgreSQL  mid_term_logs:      {cnt_logs}")

        if apply:
            await conn.execute(
                "DELETE FROM facts WHERE namespace IS NOT NULL AND namespace ~ $1",
                regex,
            )
            await conn.execute(
                """
                DELETE FROM mid_term_logs
                WHERE metadata IS NOT NULL
                  AND (metadata::jsonb ->> 'namespace') IS NOT NULL
                  AND (metadata::jsonb ->> 'namespace') ~ $1
                """,
                regex,
            )
        return int(cnt_facts or 0), int(cnt_logs or 0)
    finally:
        await conn.close()


async def _redis_cleanup(prefixes: List[str], apply: bool) -> int:
    try:
        import redis.asyncio as redis
    except ImportError:
        print("  Redis: 跳过（未安装 redis）")
        return 0

    host = _env("REDIS_HOST", "localhost")
    port = int(_env("REDIS_PORT", "6380"))
    db = int(_env("REDIS_DB", "0"))
    password = _env("REDIS_PASSWORD", "") or None

    r = redis.Redis(host=host, port=port, db=db, password=password, decode_responses=True)
    try:
        await r.ping()
    except Exception as e:
        print(f"  Redis: 跳过（无法连接: {e}）")
        await r.aclose()
        return 0

    candidates: set[str] = set()
    for pre in prefixes:
        if len(pre) < 2:
            continue
        async for key in r.scan_iter(match=f"*{pre}*", count=500):
            candidates.add(key)

    extra_checked = 0
    async for key in r.scan_iter(match="*", count=200):
        if key in candidates:
            continue
        if len(candidates) > 80000:
            break
        try:
            raw = await r.get(key)
        except Exception:
            continue
        if not raw or not raw.strip().startswith("{"):
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        ns = data.get("namespace") or (data.get("metadata") or {}).get("namespace")
        if ns_matches_prefixes(ns, prefixes):
            candidates.add(key)
        extra_checked += 1
        if extra_checked >= 12000:
            break

    print(f"  Redis  待删除 key 数:          {len(candidates)}")
    if apply and candidates:
        pipe = r.pipeline()
        for k in candidates:
            pipe.unlink(k)
        await pipe.execute()
    await r.aclose()
    return len(candidates)


def _neo4j_cleanup(prefixes: List[str], apply: bool) -> Tuple[int, int]:
    """返回 (匹配总数估计, 实际删除数 apply 时)。"""
    try:
        from neo4j import GraphDatabase
    except ImportError:
        print("  Neo4j: 跳过（未安装 neo4j）")
        return 0, 0

    uri = _env("NEO4J_URI", "bolt://localhost:7688")
    user = _env("NEO4J_USER", "neo4j")
    password = _env("NEO4J_PASSWORD", "testpassword")

    try:
        driver = GraphDatabase.driver(uri, auth=(user, password))
    except Exception as e:
        print(f"  Neo4j: 跳过（无法连接: {e}）")
        return 0, 0

    count_q = """
    MATCH (n)
    WHERE n.namespace IS NOT NULL AND any(p IN $prefixes WHERE toString(n.namespace) STARTS WITH p)
    RETURN count(n) AS c
    """
    del_q = """
    MATCH (n)
    WHERE n.namespace IS NOT NULL AND any(p IN $prefixes WHERE toString(n.namespace) STARTS WITH p)
    WITH n LIMIT 2000
    DETACH DELETE n
    """

    total_deleted = 0
    try:
        with driver.session() as session:
            n_match = session.run(count_q, prefixes=prefixes).single()["c"]
            print(f"  Neo4j  匹配节点（约）:        {n_match}")
            if apply and n_match:
                while True:
                    result = session.run(del_q, prefixes=prefixes)
                    summary = result.consume()
                    batch = int(summary.counters.nodes_deleted)
                    total_deleted += batch
                    if batch == 0:
                        break
        return int(n_match or 0), total_deleted if apply else 0
    except Exception as e:
        print(f"  Neo4j: 错误 {e}")
        return 0, 0
    finally:
        driver.close()


def _qdrant_cleanup(prefixes: List[str], apply: bool) -> Tuple[int, int]:
    """(扫描数, 删除或匹配数)。"""
    try:
        from qdrant_client import QdrantClient
        from qdrant_client.models import PointIdsList
    except ImportError:
        print("  Qdrant: 跳过（未安装 qdrant_client）")
        return 0, 0

    host = _env("QDRANT_HOST", "localhost")
    port = int(_env("QDRANT_PORT", "6334"))
    collection = _env("QDRANT_COLLECTION", "memory_vectors")

    client = QdrantClient(host=host, port=port, prefer_grpc=False, check_compatibility=False)
    try:
        names = [c.name for c in client.get_collections().collections]
        if collection not in names:
            print(f"  Qdrant: 集合 {collection} 不存在，跳过")
            return 0, 0
    except Exception as e:
        print(f"  Qdrant: 跳过（无法连接: {e}）")
        try:
            client.close()
        except Exception:
            pass
        return 0, 0

    scanned = 0
    matched = 0
    offset = None
    try:
        while True:
            points, next_offset = client.scroll(
                collection_name=collection,
                limit=256,
                offset=offset,
                with_payload=True,
                with_vectors=False,
            )
            if not points:
                break
            scanned += len(points)
            ids: List = []
            for pt in points:
                pl = pt.payload or {}
                ns = pl.get("namespace")
                if ns_matches_prefixes(ns, prefixes):
                    ids.append(pt.id)
                    matched += 1
            if ids and apply:
                client.delete(
                    collection_name=collection,
                    points_selector=PointIdsList(points=ids),
                )
            offset = next_offset
            if offset is None:
                break
        print(f"  Qdrant 扫描 points:            {scanned}")
        print(f"  Qdrant 命中 namespace:        {matched}")
        return scanned, matched
    except Exception as e:
        print(f"  Qdrant: 错误 {e}")
        return scanned, matched
    finally:
        try:
            client.close()
        except Exception:
            pass


def merge_patterns(extra: Sequence[str]) -> List[str]:
    patterns = list(DEFAULT_NS_LIKE_PATTERNS)
    for p in extra:
        p = (p or "").strip()
        if not p:
            continue
        if not p.endswith("%"):
            p = p + "%"
        if p not in patterns:
            patterns.append(p)
    return patterns


async def main_async(args: argparse.Namespace) -> None:
    patterns = merge_patterns(args.prefix or [])
    prefixes = prefixes_from_patterns(patterns)
    regex = _pg_regex(prefixes)

    print("命名空间前缀（由 LIKE 模式推导）:")
    for p in prefixes:
        print(f"   - {p}")
    print(f"\nPostgreSQL 正则: {regex}")
    print(f"\n模式: {'APPLY 删除' if args.apply else 'DRY-RUN 仅统计'}\n")

    f_cnt, l_cnt = await _pg_cleanup(regex, args.apply)
    r_cnt = await _redis_cleanup(prefixes, args.apply)

    loop = asyncio.get_running_loop()
    n_match, n_del = await loop.run_in_executor(
        None, lambda: _neo4j_cleanup(prefixes, args.apply)
    )
    q_scan, q_match = await loop.run_in_executor(
        None, lambda: _qdrant_cleanup(prefixes, args.apply)
    )

    print("\n汇总:")
    print(f"  PostgreSQL facts 行:          {f_cnt}")
    print(f"  PostgreSQL mid_term_logs:   {l_cnt}")
    print(f"  Redis keys:                 {r_cnt}")
    print(f"  Neo4j 匹配节点:             {n_match}  删除: {n_del if args.apply else 0}")
    print(f"  Qdrant 扫描 / 命中:         {q_scan} / {q_match}")
    if not args.apply:
        print("\n未执行删除。确认无误后运行: python scripts/cleanup_test_namespaces.py --apply")


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="清理测试遗留命名空间数据")
    p.add_argument("--apply", action="store_true", help="执行删除（默认只统计）")
    p.add_argument(
        "--prefix",
        action="append",
        default=[],
        metavar="PREFIX",
        help="额外命名空间前缀（自动加 %% 后缀用于 LIKE）；可重复，例如 --prefix mybench/",
    )
    return p


if __name__ == "__main__":
    asyncio.run(main_async(build_arg_parser().parse_args()))
