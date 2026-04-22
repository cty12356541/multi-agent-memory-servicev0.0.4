"""
大规模精确计时召回测试 (v7 重构版)
用法: python scripts/massive_recall_timing.py [write|recall|crud|all] [--probe-layers]
  write  - Phase 1: 批量写入 ~350 条记忆
  recall - Phase 2: 多维度召回 100 条查询 (维度内去重)
  crud   - Phase 3: CRUD 循环测试 (Create→Read→Update→Read→Delete→Read)
  all    - 全部执行（默认）
  --probe-layers — 召回结束后对前 5 条语义查询做单层逐层延迟探测
"""
import asyncio
import os
import re
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Set  # noqa: UP006,UP035

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from ts1.fixtures.massive_recall_dataset import (
    CRUD_TEST_ITEMS,
    MEMORIES,
    QUERIES,
    RECALL_LAYER_VALUES,
    QUERY_RANGE_SEMANTIC,
    QUERY_RANGE_EXACT,
    QUERY_RANGE_CROSS,
    QUERY_RANGE_BOUNDARY,
    QUERY_RANGE_CRUD,
    fmt_ms,
    keyword_hit,
    percentile,
    total_memory_count,
)

sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
sys.stderr.reconfigure(encoding="utf-8", line_buffering=True)


def log(msg=""):
    print(msg, flush=True)


# ── Configuration ──
NAMESPACE = "timing-v9-parallel"
AGENT_ID = "test-agent"
BASE_URL = "http://localhost:8000"
WRITE_CONCURRENCY = 2
CRUD_CONCURRENCY = 4
INDEX_WAIT_SECONDS = 15
REQUEST_TIMEOUT = 180


# ──────────────────────────────────────────────────────────────────
# Phase 0: Auth + health
# ──────────────────────────────────────────────────────────────────
async def do_auth(client) -> Dict[str, str]:
    """Authenticate and return headers."""
    log("\n  [认证中...]")
    r = await client.post(
        "/api/v1/auth/login",
        json={"username": "e2e_tester", "password": "TestPass123!"},
    )
    token = r.json()["tokens"]["access_token"]
    headers = {"Authorization": "Bearer {token}".format(token=token)}
    log("  ✅ 认证成功 token=...{t}".format(t=token[-20:]))
    return headers


async def do_health_check(client):
    """Quick health probe."""
    try:
        r = await client.get("/api/v1/health")
        status = r.status_code
        log("  ✅ Health check: HTTP {s}".format(s=status))
    except Exception as exc:
        log("  ⚠️  Health check failed: {e}".format(e=exc))


# ──────────────────────────────────────────────────────────────────
# Phase 1: Mass Write (~350 memories, semaphore-gated)
# ──────────────────────────────────────────────────────────────────
def _parse_routing(content_msg: str) -> List[str]:
    """Extract store/log names from the content message routing string."""
    route_start = content_msg.find("[路由:")
    if route_start < 0:
        return []
    route_str = content_msg[route_start:]
    return re.findall(r"(\w+_store|\w+_log)", route_str)


def _log_write_nlp(idx: int, total: int, data: dict, elapsed: float, ok: bool):
    """Print NLP routing details for a single write result."""
    content_msg = data.get("content", "")
    routes_list = _parse_routing(content_msg)
    routing_details = data.get("routing_details", {})
    nlp_entities = data.get("nlp_entities", [])
    nlp_relations = data.get("nlp_relations", [])
    importance_score = data.get("importance_score", 0)

    tag = "✅" if ok else "❌"
    log("          {tag} {ms} importance={imp:.2f}".format(
        tag=tag, ms=fmt_ms(elapsed), imp=importance_score,
    ))
    log("             NLP实体: {e}".format(e=nlp_entities))
    rel_display = nlp_relations[:5]
    suffix = "..." if len(nlp_relations) > 5 else ""
    log("             NLP关系: {r}{s}".format(r=rel_display, s=suffix))

    for dim_name, dim_info in routing_details.items():
        desc = dim_info.get("description", dim_name)
        if dim_name == "neo4j_store":
            nodes = dim_info.get("nodes", [])
            edges = dim_info.get("edges", [])
            log("             [{d}] {nn}个节点, {ne}条边".format(d=desc, nn=len(nodes), ne=len(edges)))
            for n in nodes[:3]:
                log("               节点: {name} [{t}]".format(name=n.get("name"), t=n.get("type")))
            for e in edges[:3]:
                log("               边: {edge}".format(edge=e))
        elif dim_name == "postgres_fact_store":
            triples = dim_info.get("triples", [])
            log("             [{d}] {nt}条SPO三元组".format(d=desc, nt=len(triples)))
            for t_item in triples[:3]:
                log("               {s} --[{p}]--> {o}".format(
                    s=t_item.get("subject"), p=t_item.get("predicate"), o=t_item.get("object"),
                ))
        elif dim_name == "qdrant_store":
            ents = dim_info.get("entities", [])
            kws = dim_info.get("keywords", [])
            log("             [{d}] 实体={e} 关键词={k}".format(d=desc, e=ents[:5], k=kws[:5]))
        elif dim_name == "mid_term_log_store":
            log("             [{d}] 原文+NLP标注".format(d=desc))
        elif dim_name == "redis_store":
            log("             [{d}] 缓存+倒排索引".format(d=desc))


async def _write_one(semaphore, client, headers, category, content, global_idx, total):
    """Write a single memory with semaphore gating."""
    async with semaphore:
        log("  [{i:3d}/{t}] 写入: {c}".format(i=global_idx, t=total, c=content))
        t0 = time.perf_counter()
        try:
            r = await client.post(
                "/api/v1/memory/write",
                json={
                    "content": content,
                    "namespace": NAMESPACE,
                    "agent_id": AGENT_ID,
                    "mem_type": "knowledge",
                },
                headers=headers,
            )
            elapsed = (time.perf_counter() - t0) * 1000
            data = r.json()
            ok = data.get("success", False)
            bid = data.get("block_id", "")
            content_msg = data.get("content", "")
            routing_details = data.get("routing_details", {})
            nlp_entities = data.get("nlp_entities", [])
            nlp_relations = data.get("nlp_relations", [])
            importance_score = data.get("importance_score", 0)

            _log_write_nlp(global_idx, total, data, elapsed, ok)

            return {
                "category": category,
                "ok": ok,
                "ms": elapsed,
                "block_id": bid,
                "status": r.status_code,
                "routes": list(routing_details.keys()) if routing_details else [],
                "content": content,
                "routing_details": routing_details,
                "nlp_entities": nlp_entities,
                "nlp_relations": nlp_relations,
                "importance_score": importance_score,
            }
        except Exception as exc:
            elapsed = (time.perf_counter() - t0) * 1000
            log("          💥 异常: {e}".format(e=exc))
            return {
                "category": category,
                "ok": False,
                "ms": elapsed,
                "block_id": "",
                "status": -1,
                "content": content,
                "error": str(exc),
            }


async def do_write(client, headers):
    """Phase 1: Mass write all memories with semaphore concurrency."""
    total = total_memory_count()
    log("\n" + "=" * 70)
    log("  📝 Phase 1: 批量写入 — {n}条记忆 ({c}分类)".format(n=total, c=len(MEMORIES)))
    log("=" * 70)

    semaphore = asyncio.Semaphore(WRITE_CONCURRENCY)
    write_results: List[Dict[str, Any]] = []
    write_by_category: Dict[str, Dict[str, Any]] = {}
    global_idx = 0
    tasks = []

    for category in MEMORIES:
        write_by_category[category] = {"ok": 0, "fail": 0, "times": [], "stores": {}}

    for category, items in MEMORIES.items():
        log("\n  ── 分类: {cat} ({n}条) ──".format(cat=category, n=len(items)))
        for content in items:
            global_idx += 1
            tasks.append(
                _write_one(semaphore, client, headers, category, content, global_idx, total)
            )

    write_results = await asyncio.gather(*tasks)

    # Aggregate by category
    for w in write_results:
        cat = w["category"]
        if cat not in write_by_category:
            write_by_category[cat] = {"ok": 0, "fail": 0, "times": [], "stores": {}}
        info = write_by_category[cat]
        info["times"].append(w["ms"])
        if w["ok"]:
            info["ok"] += 1
            for rs in w.get("routes", []):
                info["stores"][rs] = info["stores"].get(rs, 0) + 1
        else:
            info["fail"] += 1

    # Category summaries
    for cat, info in write_by_category.items():
        avg_t = fmt_ms(statistics.mean(info["times"])) if info["times"] else "N/A"
        stores_summary = ", ".join("{k}:{v}".format(k=k, v=v) for k, v in sorted(info["stores"].items()))
        log("  ── {cat} 汇总: {ok}/{tot} 成功, avg={avg} ──".format(
            cat=cat, ok=info["ok"], tot=info["ok"] + info["fail"], avg=avg_t,
        ))
        log("     维度写入: {s}".format(s=stores_summary))

    # Overall summary
    ok_count = sum(1 for w in write_results if w["ok"])
    fail_count = len(write_results) - ok_count
    all_ms = sorted(w["ms"] for w in write_results)

    log("\n  ══════ Phase 1 写入完成 ══════")
    log("  成功: {ok}/{tot}  失败: {fail}".format(ok=ok_count, tot=len(write_results), fail=fail_count))
    log(
        "  延迟: avg={avg} P50={p50} P95={p95} P99={p99} max={mx} min={mn}".format(
            avg=fmt_ms(statistics.mean(all_ms)),
            p50=fmt_ms(percentile(all_ms, 50)),
            p95=fmt_ms(percentile(all_ms, 95)),
            p99=fmt_ms(percentile(all_ms, 99)),
            mx=fmt_ms(all_ms[-1]),
            mn=fmt_ms(all_ms[0]),
        )
    )

    log("\n  ⏳ 等待{sec}秒确保异步索引完成...".format(sec=INDEX_WAIT_SECONDS))
    for i in range(INDEX_WAIT_SECONDS, 0, -1):
        log("  ... {i}s".format(i=i))
        await asyncio.sleep(1)

    return write_results, write_by_category


# ──────────────────────────────────────────────────────────────────
# Phase 2: Multi-dimension recall with PER-DIMENSION dedup
# ──────────────────────────────────────────────────────────────────
def _extract_layer(mc: Dict[str, Any]) -> str:
    """Extract the dimension/layer name from a memcube."""
    meta = mc.get("metadata", {})
    return meta.get("_layer", meta.get("layer", mc.get("type", "?")))


def _per_dimension_dedup(memcubes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Deduplicate WITHIN each dimension only (not cross-dimension).

    Returns a list where each (layer, original_text) pair appears at most once,
    but the same text CAN appear from different layers.
    """
    seen_per_layer: Dict[str, Set[str]] = defaultdict(set)
    result: List[Dict[str, Any]] = []
    for mc in memcubes:
        layer = _extract_layer(mc)
        orig = mc.get("content", {}).get("original_text", "")
        key = orig[:200]  # truncate for set key
        if key not in seen_per_layer[layer]:
            seen_per_layer[layer].add(key)
            result.append(mc)
    return result


def _log_recall_nlp(q: str, memcubes: List[Dict[str, Any]], per_dim_counts: Dict[str, int]):
    """Print NLP routing visibility for a recall result."""
    log("  │ NLP查询分析:")
    # Show per-dimension result counts
    parts = []
    for dim, cnt in sorted(per_dim_counts.items()):
        if cnt > 0:
            parts.append("{d}={n}".format(d=dim, n=cnt))
    log("  │ 维度命中: {p}".format(p=", ".join(parts) if parts else "(无)"))

    # Show per-dimension top scores
    dim_scores: Dict[str, List[float]] = defaultdict(list)
    for mc in memcubes:
        layer = _extract_layer(mc)
        score = mc.get("metadata", {}).get("score")
        if isinstance(score, (int, float)):
            dim_scores[layer].append(float(score))
    for dim, scores in sorted(dim_scores.items()):
        scores.sort(reverse=True)
        top = scores[0] if scores else 0
        log("  │   {d}: top_score={s:.4f} ({n}条)".format(d=dim, s=top, n=len(scores)))


async def do_recall(client, headers):
    """Phase 2: Multi-dimension recall with per-dimension dedup."""
    total_queries = len(QUERIES)
    log("\n" + "=" * 70)
    log("  🔍 Phase 2: 多维度召回 — {n}条查询 (维度内去重)".format(n=total_queries))
    log("=" * 70)

    recall_results: List[Dict[str, Any]] = []
    # Per-dimension hit tracking across all queries
    dim_hits_total: Dict[str, int] = defaultdict(int)
    # Per-query dimension coverage matrix
    dimension_matrix: List[Dict[str, Any]] = []

    for qi, query_info in enumerate(QUERIES):
        q = query_info["q"]
        expect_cat = query_info["expect_category"]
        expect_kw = query_info["expect_keywords"]

        q_display = q if q else "(空)"
        log("\n  ┌─ Q#{qi:02d}/{tot} [{cat}]".format(qi=qi + 1, tot=total_queries, cat=expect_cat))
        log("  │ 查询: \"{qd}\"".format(qd=q_display))

        t0 = time.perf_counter()
        try:
            r = await client.post(
                "/api/v1/memory/recall",
                json={"query": q, "namespace": NAMESPACE, "agent_id": AGENT_ID, "limit": 10},
                headers=headers,
            )
            elapsed = (time.perf_counter() - t0) * 1000
            data = r.json()
        except Exception as exc:
            elapsed = (time.perf_counter() - t0) * 1000
            log("  │ 💥 异常: {e}".format(e=exc))
            data = {"total": 0, "memcubes": []}

        raw_total = data.get("total", 0)
        raw_memcubes = data.get("memcubes", [])

        # Per-dimension dedup
        memcubes = _per_dimension_dedup(raw_memcubes)
        total = len(memcubes)

        # Track per-dimension counts
        per_dim_counts: Dict[str, int] = defaultdict(int)
        for mc in memcubes:
            layer = _extract_layer(mc)
            per_dim_counts[layer] += 1
            dim_hits_total[layer] += 1

        kw_hit = keyword_hit(memcubes, expect_kw)

        hit_tag = "✅ HIT" if kw_hit else ("❌ NO_RESULT" if total == 0 else "⚠️ MISS")
        dedup_note = " (去重前{rt})".format(rt=raw_total) if raw_total != total else ""
        log("  │ 结果: {tot}条{note}  延迟: {ms}  [{tag}]".format(
            tot=total, note=dedup_note, ms=fmt_ms(elapsed), tag=hit_tag,
        ))

        # NLP routing visibility
        _log_recall_nlp(q, memcubes, per_dim_counts)

        # Show individual results grouped by dimension
        dims_order: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for mc in memcubes:
            layer = _extract_layer(mc)
            dims_order[layer].append(mc)

        for dim_name, dim_mcs in sorted(dims_order.items()):
            log("  │ ── [{dim}] ({n}条) ──".format(dim=dim_name, n=len(dim_mcs)))
            for i, mc in enumerate(dim_mcs):
                orig = mc.get("content", {}).get("original_text", "")
                meta = mc.get("metadata", {})
                reason = meta.get("reason", "?")
                score = meta.get("score", "N/A")
                if isinstance(score, float):
                    score = "{:.4f}".format(score)
                entities = mc.get("content", {}).get("entities", []) if isinstance(mc.get("content"), dict) else []
                log("  │   #{i} via={r} score={s}".format(i=i + 1, r=reason, s=score))
                log("  │     entities={e}".format(e=entities))
                log("  │     {o}".format(o=orig))

        log("  └─")

        recall_results.append({
            "idx": qi + 1,
            "query": q,
            "expect_category": expect_cat,
            "expect_keywords": expect_kw,
            "ms": elapsed,
            "total": total,
            "raw_total": raw_total,
            "memcubes": memcubes,
            "kw_hit": kw_hit,
            "per_dim_counts": dict(per_dim_counts),
        })

        dimension_matrix.append({
            "idx": qi + 1,
            "query": q,
            "dims": dict(per_dim_counts),
        })

    # Print dimension coverage matrix
    _print_dimension_matrix(dimension_matrix)

    return recall_results, dimension_matrix


def _print_dimension_matrix(matrix: List[Dict[str, Any]]):
    """Print a dimension coverage matrix for all queries."""
    all_dims = set()
    for entry in matrix:
        all_dims.update(entry["dims"].keys())
    all_dims = sorted(all_dims)

    log("\n  ══════ 维度覆盖矩阵 ══════")
    header = "  Query  |"
    for d in all_dims:
        short = d.replace("long_term_", "L3-").replace("short_term", "L1-ST").replace("mid_term", "L2-MT")
        header += " {s:>8s} |".format(s=short[:8])
    log(header)
    log("  " + "-" * (len(header) - 2))

    dim_query_hits: Dict[str, int] = defaultdict(int)
    total_queries = len(matrix)

    for entry in matrix:
        line = "  Q#{i:03d}  |".format(i=entry["idx"])
        for d in all_dims:
            cnt = entry["dims"].get(d, 0)
            if cnt > 0:
                line += "   ✅ {n:2d}  |".format(n=cnt)
                dim_query_hits[d] += 1
            else:
                line += "   -      |"
        log(line)

    log("  " + "-" * (len(header) - 2))
    coverage_line = "  覆盖率  |"
    for d in all_dims:
        pct = dim_query_hits[d] / total_queries * 100 if total_queries > 0 else 0
        coverage_line += "  {p:5.1f}%  |".format(p=pct)
    log(coverage_line)
    log("")


# ──────────────────────────────────────────────────────────────────
# Phase 3: CRUD Cycle (Create→Read→Update→Read→Delete→Read)
# ──────────────────────────────────────────────────────────────────
async def do_crud(client, headers):
    """Phase 3: CRUD cycle test on CRUD_TEST_ITEMS."""
    log("\n" + "=" * 70)
    log("  🔄 Phase 3: CRUD 循环测试 — {n}个测试项".format(n=len(CRUD_TEST_ITEMS)))
    log("=" * 70)

    crud_results: List[Dict[str, Any]] = []

    for idx, item in enumerate(CRUD_TEST_ITEMS):
        content = item["content"]
        update_text = item["update_text"]
        expect_entities = item["expect_entities"]
        delete_keywords = item["expect_after_delete_keywords"]

        log("\n  ── CRUD#{i:02d}/{tot} ──".format(i=idx + 1, tot=len(CRUD_TEST_ITEMS)))
        log("  原始: {c}".format(c=content[:80]))

        result: Dict[str, Any] = {
            "idx": idx + 1,
            "content": content,
            "steps": {},
        }

        # ── Step 1: CREATE ──
        log("  │ Step 1: CREATE")
        t0 = time.perf_counter()
        try:
            r = await client.post(
                "/api/v1/memory/write",
                json={
                    "content": content,
                    "namespace": NAMESPACE,
                    "agent_id": AGENT_ID,
                    "mem_type": "knowledge",
                },
                headers=headers,
            )
            elapsed = (time.perf_counter() - t0) * 1000
            data = r.json()
            ok = data.get("success", False)
            mem_id = data.get("block_id", "")
            routing_details = data.get("routing_details", {})
            nlp_entities = data.get("nlp_entities", [])

            log("  │   {tag} {ms} id={bid}".format(
                tag="✅" if ok else "❌", ms=fmt_ms(elapsed), bid=mem_id,
            ))
            log("  │   NLP实体: {e}".format(e=nlp_entities))
            for dim_name, dim_info in routing_details.items():
                desc = dim_info.get("description", dim_name)
                log("  │   路由: [{d}]".format(d=desc))

            result["steps"]["create"] = {"ok": ok, "ms": elapsed, "mem_id": mem_id}

            if not ok:
                log("  │   ⚠️ 创建失败，跳过后续步骤")
                crud_results.append(result)
                continue
        except Exception as exc:
            elapsed = (time.perf_counter() - t0) * 1000
            log("  │   💥 CREATE异常: {e}".format(e=exc))
            result["steps"]["create"] = {"ok": False, "ms": elapsed, "error": str(exc)}
            crud_results.append(result)
            continue

        # Wait a moment for indexing
        await asyncio.sleep(0.5)

        # ── Step 2: READ (verify creation) ──
        log("  │ Step 2: READ (验证创建)")
        await _crud_read_step(client, headers, content[:30], expect_entities, result, "read_after_create")

        # ── Step 3: UPDATE (delete old + rewrite with new text) ──
        log("  │ Step 3: UPDATE (删除旧→写入新)")
        update_mem_id = ""

        # Delete the original
        t0 = time.perf_counter()
        try:
            del_r = await client.delete(
                "/api/v1/memory/{mid}?namespace={ns}".format(mid=mem_id, ns=NAMESPACE),
                headers=headers,
            )
            del_elapsed = (time.perf_counter() - t0) * 1000
            del_ok = del_r.status_code < 300
            log("  │   删除旧记录: {tag} {ms}".format(
                tag="✅" if del_ok else "❌", ms=fmt_ms(del_elapsed),
            ))
        except Exception as exc:
            del_elapsed = (time.perf_counter() - t0) * 1000
            del_ok = False
            log("  │   💥 删除旧记录异常: {e}".format(e=exc))

        # Write the updated version
        await asyncio.sleep(0.3)
        t0 = time.perf_counter()
        try:
            wr_r = await client.post(
                "/api/v1/memory/write",
                json={
                    "content": update_text,
                    "namespace": NAMESPACE,
                    "agent_id": AGENT_ID,
                    "mem_type": "knowledge",
                },
                headers=headers,
            )
            wr_elapsed = (time.perf_counter() - t0) * 1000
            wr_data = wr_r.json()
            wr_ok = wr_data.get("success", False)
            update_mem_id = wr_data.get("block_id", "")
            wr_routing = wr_data.get("routing_details", {})

            log("  │   写入更新版: {tag} {ms} id={bid}".format(
                tag="✅" if wr_ok else "❌", ms=fmt_ms(wr_elapsed), bid=update_mem_id,
            ))
            for dim_name, dim_info in wr_routing.items():
                desc = dim_info.get("description", dim_name)
                log("  │   路由: [{d}]".format(d=desc))

            result["steps"]["update"] = {
                "ok": wr_ok,
                "delete_ms": del_elapsed,
                "write_ms": wr_elapsed,
                "new_mem_id": update_mem_id,
            }
        except Exception as exc:
            wr_elapsed = (time.perf_counter() - t0) * 1000
            log("  │   💥 UPDATE写入异常: {e}".format(e=exc))
            result["steps"]["update"] = {"ok": False, "ms": wr_elapsed, "error": str(exc)}

        # ── Step 4: READ (verify update) ──
        await asyncio.sleep(0.5)
        log("  │ Step 4: READ (验证更新)")
        await _crud_read_step(
            client, headers, update_text[:30],
            expect_entities, result, "read_after_update",
        )

        # ── Step 5: DELETE ──
        log("  │ Step 5: DELETE")
        t0 = time.perf_counter()
        try:
            del_r = await client.delete(
                "/api/v1/memory/{mid}?namespace={ns}".format(mid=update_mem_id, ns=NAMESPACE),
                headers=headers,
            )
            elapsed = (time.perf_counter() - t0) * 1000
            del_ok = del_r.status_code < 300
            log("  │   {tag} {ms}".format(tag="✅" if del_ok else "❌", ms=fmt_ms(elapsed)))
            result["steps"]["delete"] = {"ok": del_ok, "ms": elapsed}
        except Exception as exc:
            elapsed = (time.perf_counter() - t0) * 1000
            log("  │   💥 DELETE异常: {e}".format(e=exc))
            result["steps"]["delete"] = {"ok": False, "ms": elapsed, "error": str(exc)}

        # ── Step 6: READ (verify deletion) ──
        await asyncio.sleep(0.5)
        log("  │ Step 6: READ (验证删除)")
        t0 = time.perf_counter()
        try:
            r = await client.post(
                "/api/v1/memory/recall",
                json={
                    "query": content[:30],
                    "namespace": NAMESPACE,
                    "agent_id": AGENT_ID,
                    "limit": 10,
                },
                headers=headers,
            )
            elapsed = (time.perf_counter() - t0) * 1000
            data = r.json()
            memcubes = data.get("memcubes", [])
            # Check if the deleted content is still present
            still_found = False
            for mc in memcubes:
                orig = mc.get("content", {}).get("original_text", "")
                if any(kw.lower() in orig.lower() for kw in delete_keywords):
                    still_found = True
                    break

            per_dim_counts: Dict[str, int] = defaultdict(int)
            for mc in memcubes:
                layer = _extract_layer(mc)
                per_dim_counts[layer] += 1

            tag = "❌ 数据仍存在!" if still_found else "✅ 已彻底删除"
            log("  │   {tag} {ms} 召回结果={n}条".format(
                tag=tag, ms=fmt_ms(elapsed), n=len(memcubes),
            ))
            dim_parts = ["{d}={n}".format(d=d, n=n) for d, n in sorted(per_dim_counts.items())]
            log("  │   维度命中: {p}".format(p=", ".join(dim_parts) if dim_parts else "(无)"))

            result["steps"]["read_after_delete"] = {
                "ms": elapsed,
                "total": len(memcubes),
                "still_found": still_found,
                "per_dim_counts": dict(per_dim_counts),
            }
        except Exception as exc:
            elapsed = (time.perf_counter() - t0) * 1000
            log("  │   💥 READ(删除验证)异常: {e}".format(e=exc))
            result["steps"]["read_after_delete"] = {"ms": elapsed, "error": str(exc)}

        log("  └─")
        crud_results.append(result)

    # CRUD summary
    _crud_summary(crud_results)

    return crud_results


async def _crud_read_step(client, headers, query_text, expect_entities, result, step_name):
    """Execute a READ step in the CRUD cycle and record per-dimension results."""
    t0 = time.perf_counter()
    try:
        r = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": query_text,
                "namespace": NAMESPACE,
                "agent_id": AGENT_ID,
                "limit": 10,
            },
            headers=headers,
        )
        elapsed = (time.perf_counter() - t0) * 1000
        data = r.json()
        memcubes = data.get("memcubes", [])

        per_dim_counts: Dict[str, int] = defaultdict(int)
        per_dim_scores: Dict[str, List[float]] = defaultdict(list)
        entity_found = False

        for mc in memcubes:
            layer = _extract_layer(mc)
            per_dim_counts[layer] += 1
            score = mc.get("metadata", {}).get("score")
            if isinstance(score, (int, float)):
                per_dim_scores[layer].append(float(score))
            orig = mc.get("content", {}).get("original_text", "")
            if any(ent.lower() in orig.lower() for ent in expect_entities):
                entity_found = True

        tag = "✅" if entity_found else "⚠️ 实体未命中"
        log("  │   {tag} {ms} 结果={n}条".format(
            tag=tag, ms=fmt_ms(elapsed), n=len(memcubes),
        ))
        for dim, cnt in sorted(per_dim_counts.items()):
            scores = per_dim_scores.get(dim, [])
            top = max(scores) if scores else 0
            log("  │     [{d}] {n}条 top_score={s:.4f}".format(d=dim, n=cnt, s=top))

        result["steps"][step_name] = {
            "ms": elapsed,
            "total": len(memcubes),
            "entity_found": entity_found,
            "per_dim_counts": dict(per_dim_counts),
        }
    except Exception as exc:
        elapsed = (time.perf_counter() - t0) * 1000
        log("  │   💥 READ异常: {e}".format(e=exc))
        result["steps"][step_name] = {"ms": elapsed, "error": str(exc)}


def _crud_summary(crud_results: List[Dict[str, Any]]):
    """Print CRUD phase summary."""
    log("\n  ══════ Phase 3 CRUD 汇总 ══════")
    total = len(crud_results)
    create_ok = sum(1 for r in crud_results if r["steps"].get("create", {}).get("ok", False))
    read_after_create_ok = sum(1 for r in crud_results if r["steps"].get("read_after_create", {}).get("entity_found", False))
    update_ok = sum(1 for r in crud_results if r["steps"].get("update", {}).get("ok", False))
    read_after_update_ok = sum(1 for r in crud_results if r["steps"].get("read_after_update", {}).get("entity_found", False))
    delete_ok = sum(1 for r in crud_results if r["steps"].get("delete", {}).get("ok", False))
    delete_verified = sum(1 for r in crud_results if not r["steps"].get("read_after_delete", {}).get("still_found", True))

    log("  CREATE成功:     {ok}/{tot}".format(ok=create_ok, tot=total))
    log("  READ(创建验证): {ok}/{tot}".format(ok=read_after_create_ok, tot=create_ok))
    log("  UPDATE成功:     {ok}/{tot}".format(ok=update_ok, tot=create_ok))
    log("  READ(更新验证): {ok}/{tot}".format(ok=read_after_update_ok, tot=update_ok))
    log("  DELETE成功:     {ok}/{tot}".format(ok=delete_ok, tot=update_ok))
    log("  DELETE确认:     {ok}/{tot}".format(ok=delete_verified, tot=delete_ok))

    # Collect CRUD dimension stats
    dim_stats: Dict[str, int] = defaultdict(int)
    for r in crud_results:
        for step_name in ("read_after_create", "read_after_update", "read_after_delete"):
            step = r["steps"].get(step_name, {})
            for dim, cnt in step.get("per_dim_counts", {}).items():
                dim_stats[dim] += cnt

    if dim_stats:
        log("  CRUD维度统计:")
        for dim, cnt in sorted(dim_stats.items(), key=lambda x: -x[1]):
            log("    {d}: {n}次命中".format(d=dim, n=cnt))


# ──────────────────────────────────────────────────────────────────
# Layer probe (optional)
# ──────────────────────────────────────────────────────────────────
async def do_layer_probe(client, headers, max_queries: int = 5):
    """Per-layer latency probe for the first few semantic queries."""
    lo, hi = QUERY_RANGE_SEMANTIC
    semantic = [q for q in QUERIES[lo:hi] if (q.get("q") or "").strip()][:max_queries]

    log("\n" + "=" * 70)
    log("  🧭 单层召回探测 (前{n}条语义查询 × {layers}层)".format(
        n=len(semantic), layers=len(RECALL_LAYER_VALUES),
    ))
    log("=" * 70)

    for spec in semantic:
        q = spec["q"]
        log("\n  查询: {q}...".format(q=q[:60]))
        for layer in RECALL_LAYER_VALUES:
            t0 = time.perf_counter()
            try:
                r = await client.post(
                    "/api/v1/memory/recall",
                    json={
                        "query": q,
                        "namespace": NAMESPACE,
                        "agent_id": AGENT_ID,
                        "limit": 5,
                        "layers": [layer],
                    },
                    headers=headers,
                )
                ms = (time.perf_counter() - t0) * 1000
                data = r.json()
                tot = data.get("total", 0)
            except Exception as exc:
                ms = (time.perf_counter() - t0) * 1000
                tot = -1
                log("    [{l}] 💥 {e} ({ms})".format(l=layer, e=exc, ms=fmt_ms(ms)))
                continue
            log("    [{l:24s}] total={tot:2d}  {ms}".format(l=layer, tot=tot, ms=fmt_ms(ms)))


# ──────────────────────────────────────────────────────────────────
# Phase 4: Statistics + Report
# ──────────────────────────────────────────────────────────────────
async def do_stats(write_results, write_by_category, recall_results, dimension_matrix, crud_results):
    """Phase 4: Comprehensive statistics with per-dimension analysis."""
    log("\n" + "=" * 70)
    log("  📊 Phase 4: 统计报告")
    log("=" * 70)

    type_ranges = [
        (QUERY_RANGE_SEMANTIC[0], QUERY_RANGE_SEMANTIC[1], "语义查询"),
        (QUERY_RANGE_EXACT[0], QUERY_RANGE_EXACT[1], "精确查询"),
        (QUERY_RANGE_CROSS[0], QUERY_RANGE_CROSS[1], "跨域查询"),
        (QUERY_RANGE_BOUNDARY[0], QUERY_RANGE_BOUNDARY[1], "边界/异常"),
        (QUERY_RANGE_CRUD[0], QUERY_RANGE_CRUD[1], "CRUD查询"),
    ]

    # ─── Write statistics ───
    total_w = ok_w = fail_w = 0
    all_write_ms: List[float] = []

    if write_results:
        total_w = len(write_results)
        ok_w = sum(1 for w in write_results if w["ok"])
        fail_w = total_w - ok_w
        all_write_ms = sorted(w["ms"] for w in write_results)

        log("\n  ─── 写入统计 ───")
        log("  成功: {ok}/{tot}  失败: {fail}".format(ok=ok_w, tot=total_w, fail=fail_w))
        log(
            "  延迟: avg={avg} P50={p50} P95={p95} P99={p99} max={mx} min={mn}".format(
                avg=fmt_ms(statistics.mean(all_write_ms)),
                p50=fmt_ms(percentile(all_write_ms, 50)),
                p95=fmt_ms(percentile(all_write_ms, 95)),
                p99=fmt_ms(percentile(all_write_ms, 99)),
                mx=fmt_ms(all_write_ms[-1]),
                mn=fmt_ms(all_write_ms[0]),
            )
        )

        log("\n  按分类:")
        for cat, info in write_by_category.items():
            avg_t = fmt_ms(statistics.mean(info["times"])) if info["times"] else "N/A"
            p50_t = fmt_ms(percentile(sorted(info["times"]), 50)) if info["times"] else "N/A"
            log("    {cat:8s}: {ok}/{tot} 成功  avg={avg}  P50={p50}".format(
                cat=cat, ok=info["ok"], tot=info["ok"] + info["fail"], avg=avg_t, p50=p50_t,
            ))

    # ─── Recall statistics ───
    has_results: List[Dict[str, Any]] = []
    no_results: List[Dict[str, Any]] = []
    all_recall_ms: List[float] = []
    with_expect: List[Dict[str, Any]] = []
    hit_count = 0
    overall_rate = 0.0

    if recall_results:
        has_results = [r for r in recall_results if r["total"] > 0]
        no_results = [r for r in recall_results if r["total"] == 0]
        all_recall_ms = sorted(r["ms"] for r in recall_results)

        log("\n  ─── 召回统计 ───")
        log("  总查询: {tot}  有结果: {has}  无结果: {no}".format(
            tot=len(recall_results), has=len(has_results), no=len(no_results),
        ))
        log(
            "  延迟: avg={avg} P50={p50} P95={p95} P99={p99} max={mx} min={mn}".format(
                avg=fmt_ms(statistics.mean(all_recall_ms)),
                p50=fmt_ms(percentile(all_recall_ms, 50)),
                p95=fmt_ms(percentile(all_recall_ms, 95)),
                p99=fmt_ms(percentile(all_recall_ms, 99)),
                mx=fmt_ms(all_recall_ms[-1]),
                mn=fmt_ms(all_recall_ms[0]),
            )
        )

        # Per-type breakdown
        log("\n  按查询类型:")
        for start, end, label in type_ranges:
            items = [r for r in recall_results if start <= (r["idx"] - 1) < end]
            if not items:
                continue
            with_exp = [i for i in items if i["expect_keywords"]]
            hit_c = sum(1 for i in with_exp if i["kw_hit"])
            has_r = sum(1 for i in items if i["total"] > 0)
            ms_list = sorted(i["ms"] for i in items)
            rate = "{hc}/{we}".format(hc=hit_c, we=len(with_exp)) if with_exp else "N/A"
            log(
                "    {label:8s} ({n:2d}条): 命中={rate}  "
                "有结果={hr}/{tot}  "
                "avg={avg}  P50={p50}".format(
                    label=label, n=len(items), rate=rate,
                    hr=has_r, tot=len(items),
                    avg=fmt_ms(statistics.mean(ms_list)),
                    p50=fmt_ms(percentile(ms_list, 50)),
                )
            )

        with_expect = [r for r in recall_results if r["expect_keywords"]]
        hit_count = sum(1 for r in with_expect if r["kw_hit"])
        overall_rate = hit_count / len(with_expect) * 100 if with_expect else 0

        log("\n  ══════════════════════════════════")
        log("  ★ 综合召回命中率: {hc}/{we} = {rate:.1f}%".format(
            hc=hit_count, we=len(with_expect), rate=overall_rate,
        ))
        log("  ══════════════════════════════════")

        missed = [r for r in with_expect if not r["kw_hit"]]
        if missed:
            log("\n  ⚠️ 未命中查询 ({n}条):".format(n=len(missed)))
            for r in missed:
                log("    Q#{i:02d} \"{q}\" -> {tot}结果".format(
                    i=r["idx"], q=r["query"][:50], tot=r["total"],
                ))

        # Per-dimension analysis
        log("\n  ─── 维度分析 ───")
        dim_stats: Dict[str, Dict[str, Any]] = {}
        for r in recall_results:
            for dim, cnt in r.get("per_dim_counts", {}).items():
                if dim not in dim_stats:
                    dim_stats[dim] = {"hits": 0, "total_results": 0, "query_count": 0}
                dim_stats[dim]["hits"] += 1
                dim_stats[dim]["total_results"] += cnt
                dim_stats[dim]["query_count"] += 1

        for dim, stats in sorted(dim_stats.items(), key=lambda x: -x[1]["hits"]):
            coverage = stats["hits"] / len(recall_results) * 100
            avg_results = stats["total_results"] / stats["query_count"]
            log("    {d}: 命中查询数={h}/{tot} ({cov:.1f}%)  平均结果数={avg:.1f}  总结果数={tr}".format(
                d=dim, h=stats["hits"], tot=len(recall_results),
                cov=coverage, avg=avg_results, tr=stats["total_results"],
            ))

    # ─── Generate report ───
    _generate_report(
        write_results, write_by_category, all_write_ms, total_w, ok_w, fail_w,
        recall_results, all_recall_ms, has_results, no_results,
        with_expect, hit_count, overall_rate, type_ranges,
        dimension_matrix, crud_results,
    )


def _generate_report(
    write_results, write_by_category, all_write_ms, total_w, ok_w, fail_w,
    recall_results, all_recall_ms, has_results, no_results,
    with_expect, hit_count, overall_rate, type_ranges,
    dimension_matrix, crud_results,
):
    """Write the Markdown report to .sisyphus/evidence/."""
    script_dir = os.path.dirname(os.path.abspath(__file__))
    project_dir = os.path.dirname(script_dir)
    report_dir = os.path.join(project_dir, ".sisyphus", "evidence", "massive-timing-test")
    os.makedirs(report_dir, exist_ok=True)
    report_path = os.path.join(report_dir, "report.md")

    with open(report_path, "w", encoding="utf-8") as f:
        f.write("# Massive Recall Timing Test Report (v7)\n\n")
        f.write("**Timestamp**: {ts}\n".format(ts=time.strftime("%Y-%m-%d %H:%M:%S")))
        f.write("**Namespace**: `{ns}`\n\n".format(ns=NAMESPACE))

        # ─── Write section ───
        if write_results:
            f.write("## Phase 1: 写入阶段\n\n")
            f.write("- 总写入: {tot}\n- 成功: {ok}\n- 失败: {fail}\n".format(
                tot=total_w, ok=ok_w, fail=fail_w,
            ))
            f.write(
                "- 延迟: avg={avg} P50={p50} P95={p95} P99={p99} max={mx} min={mn}\n\n".format(
                    avg=fmt_ms(statistics.mean(all_write_ms)),
                    p50=fmt_ms(percentile(all_write_ms, 50)),
                    p95=fmt_ms(percentile(all_write_ms, 95)),
                    p99=fmt_ms(percentile(all_write_ms, 99)),
                    mx=fmt_ms(all_write_ms[-1]),
                    mn=fmt_ms(all_write_ms[0]),
                )
            )

            all_write_stores: Dict[str, int] = {}
            for w in write_results:
                for s in w.get("routes", []):
                    all_write_stores[s] = all_write_stores.get(s, 0) + 1
            f.write("### 写入维度总览\n\n")
            f.write("| 存储维度 | 写入次数 | 覆盖率 |\n|------|------|------|\n")
            for store, cnt in sorted(all_write_stores.items(), key=lambda x: -x[1]):
                pct = "{:.1f}%".format(cnt / ok_w * 100) if ok_w > 0 else "0%"
                f.write("| {s} | {c} | {p} |\n".format(s=store, c=cnt, p=pct))

            f.write("\n### 按分类写入统计\n\n")
            f.write("| 分类 | 成功 | 失败 | 平均延迟 | P50 | 写入维度详情 |\n")
            f.write("|------|------|------|----------|-----|------|\n")
            for cat, info in write_by_category.items():
                avg_t = fmt_ms(statistics.mean(info["times"])) if info["times"] else "N/A"
                p50_t = fmt_ms(percentile(sorted(info["times"]), 50)) if info["times"] else "N/A"
                stores = info.get("stores", {})
                stores_str = ", ".join("{k}:{v}".format(k=k.split("_")[0], v=v) for k, v in sorted(stores.items()))
                f.write("| {cat} | {ok} | {fail} | {avg} | {p50} | {ss} |\n".format(
                    cat=cat, ok=info["ok"], fail=info["fail"], avg=avg_t, p50=p50_t, ss=stores_str,
                ))

        # ─── Recall section ───
        if recall_results:
            f.write("\n## Phase 2: 召回阶段\n\n")
            f.write(
                "- 总查询: {tot}\n- 有结果: {has}\n- 无结果: {no}\n".format(
                    tot=len(recall_results), has=len(has_results), no=len(no_results),
                )
            )
            f.write(
                "- 延迟: avg={avg} P50={p50} P95={p95} P99={p99} max={mx} min={mn}\n\n".format(
                    avg=fmt_ms(statistics.mean(all_recall_ms)),
                    p50=fmt_ms(percentile(all_recall_ms, 50)),
                    p95=fmt_ms(percentile(all_recall_ms, 95)),
                    p99=fmt_ms(percentile(all_recall_ms, 99)),
                    mx=fmt_ms(all_recall_ms[-1]),
                    mn=fmt_ms(all_recall_ms[0]),
                )
            )

            f.write("### 按查询类型\n\n")
            f.write("| 类型 | 数量 | 命中率 | 有结果 | 平均延迟 | P50 |\n")
            f.write("|------|------|--------|--------|----------|-----|\n")
            for start, end, label in type_ranges:
                items = [r for r in recall_results if start <= (r["idx"] - 1) < end]
                if not items:
                    continue
                with_exp = [i for i in items if i["expect_keywords"]]
                hit_c = sum(1 for i in with_exp if i["kw_hit"])
                has_r = sum(1 for i in items if i["total"] > 0)
                ms_l = sorted(i["ms"] for i in items)
                rate = "{hc}/{we}".format(hc=hit_c, we=len(with_exp)) if with_exp else "N/A"
                f.write(
                    "| {label} | {n} | {rate} | {hr}/{tot} | "
                    "{avg} | {p50} |\n".format(
                        label=label, n=len(items), rate=rate,
                        hr=has_r, tot=len(items),
                        avg=fmt_ms(statistics.mean(ms_l)),
                        p50=fmt_ms(percentile(ms_l, 50)),
                    )
                )

            f.write(
                "\n### 综合召回命中率\n\n**{hc}/{we} = {rate:.1f}%**\n".format(
                    hc=hit_count, we=len(with_expect), rate=overall_rate,
                )
            )

            # Dimension coverage matrix in report
            f.write("\n### 维度覆盖矩阵\n\n")
            all_dims = set()
            for entry in dimension_matrix:
                all_dims.update(entry["dims"].keys())
            all_dims = sorted(all_dims)

            header = "| Query |"
            sep = "|-------|"
            for d in all_dims:
                short = d.replace("long_term_", "L3-").replace("short_term", "L1-ST").replace("mid_term", "L2-MT")
                header += " {s} |".format(s=short[:12])
                sep += "------|"
            f.write(header + "\n")
            f.write(sep + "\n")

            dim_query_hits: Dict[str, int] = defaultdict(int)
            for entry in dimension_matrix:
                line = "| Q#{i:03d} |".format(i=entry["idx"])
                for d in all_dims:
                    cnt = entry["dims"].get(d, 0)
                    if cnt > 0:
                        line += " ✅{n} |".format(n=cnt)
                        dim_query_hits[d] += 1
                    else:
                        line += " - |"
                f.write(line + "\n")

            f.write("\n**维度覆盖率:**\n\n")
            for d in all_dims:
                pct = dim_query_hits[d] / len(dimension_matrix) * 100 if dimension_matrix else 0
                f.write("- {d}: {p:.1f}%\n".format(d=d, p=pct))

            # Per-dimension recall stats
            f.write("\n### 多维度召回统计\n\n")
            dim_counts: Dict[str, int] = {}
            dim_reason_counts: Dict[str, int] = {}
            for r in recall_results:
                for mc in r.get("memcubes", []):
                    mtype = mc.get("type", "?")
                    meta = mc.get("metadata", {})
                    reason = meta.get("reason", "?")
                    dim_key = mtype
                    dim_counts[dim_key] = dim_counts.get(dim_key, 0) + 1
                    reason_key = "{mt} ({r})".format(mt=mtype, r=reason)
                    dim_reason_counts[reason_key] = dim_reason_counts.get(reason_key, 0) + 1

            f.write("#### 按存储维度\n\n")
            f.write("| 维度 (存储层) | 召回次数 | 占比 |\n|------|------|------|\n")
            total_results = sum(dim_counts.values())
            for dim, cnt in sorted(dim_counts.items(), key=lambda x: -x[1]):
                pct = "{:.1f}%".format(cnt / total_results * 100) if total_results > 0 else "0%"
                f.write("| {d} | {c} | {p} |\n".format(d=dim, c=cnt, p=pct))

            f.write("\n#### 按召回路径\n\n")
            f.write("| 维度+路径 | 召回次数 |\n|------|------|\n")
            for dim_reason, cnt in sorted(dim_reason_counts.items(), key=lambda x: -x[1]):
                f.write("| {dr} | {c} |\n".format(dr=dim_reason, c=cnt))

            # Per-query detail
            f.write("\n### 逐条查询详情\n\n")
            for r in recall_results:
                q_disp = r["query"] if r["query"] else "(空)"
                f.write("#### Q#{i:02d}: \"{q}\"\n\n".format(i=r["idx"], q=q_disp))
                f.write("- 期望: {cat} / {kw}\n".format(cat=r["expect_category"], kw=r["expect_keywords"]))
                f.write(
                    "- 结果: {tot}条 (去重前{raw}), 延迟: {ms}, "
                    "命中: {tag}\n".format(
                        tot=r["total"], raw=r.get("raw_total", r["total"]),
                        ms=fmt_ms(r["ms"]),
                        tag="✅" if r["kw_hit"] else "❌",
                    )
                )

                if r["memcubes"]:
                    dims_seen: Dict[str, int] = {}
                    for mc in r["memcubes"]:
                        layer = _extract_layer(mc)
                        dims_seen[layer] = dims_seen.get(layer, 0) + 1
                    f.write("- 命中维度: {d}\n\n".format(d=dict(dims_seen)))

                    for i, mc in enumerate(r["memcubes"]):
                        orig = mc.get("content", {}).get("original_text", "")
                        meta = mc.get("metadata", {})
                        score = meta.get("score", mc.get("score", "N/A"))
                        if isinstance(score, float):
                            score = "{:.4f}".format(score)
                        layer = _extract_layer(mc)
                        reason = meta.get("reason", "?")
                        entities = mc.get("content", {}).get("entities", []) if isinstance(mc.get("content"), dict) else []
                        f.write("{n}. [{l}] via={r} score={s}\n".format(n=i + 1, l=layer, r=reason, s=score))
                        f.write("   entities={e}\n".format(e=entities))
                        f.write("   content: {o}\n".format(o=orig))
                    f.write("\n")
                else:
                    f.write("- (无结果)\n\n")

        # ─── CRUD section ───
        if crud_results:
            f.write("\n## Phase 3: CRUD 循环测试\n\n")
            total = len(crud_results)
            create_ok = sum(1 for r in crud_results if r["steps"].get("create", {}).get("ok", False))
            read_after_create = sum(1 for r in crud_results if r["steps"].get("read_after_create", {}).get("entity_found", False))
            update_ok = sum(1 for r in crud_results if r["steps"].get("update", {}).get("ok", False))
            read_after_update = sum(1 for r in crud_results if r["steps"].get("read_after_update", {}).get("entity_found", False))
            delete_ok = sum(1 for r in crud_results if r["steps"].get("delete", {}).get("ok", False))
            delete_verified = sum(1 for r in crud_results if not r["steps"].get("read_after_delete", {}).get("still_found", True))

            f.write("### CRUD 汇总\n\n")
            f.write("| 步骤 | 成功数 | 总数 |\n|------|--------|------|\n")
            f.write("| CREATE | {ok} | {tot} |\n".format(ok=create_ok, tot=total))
            f.write("| READ(创建验证) | {ok} | {tot} |\n".format(ok=read_after_create, tot=create_ok))
            f.write("| UPDATE | {ok} | {tot} |\n".format(ok=update_ok, tot=create_ok))
            f.write("| READ(更新验证) | {ok} | {tot} |\n".format(ok=read_after_update, tot=update_ok))
            f.write("| DELETE | {ok} | {tot} |\n".format(ok=delete_ok, tot=update_ok))
            f.write("| DELETE确认 | {ok} | {tot} |\n".format(ok=delete_verified, tot=delete_ok))

            f.write("\n### 逐条CRUD详情\n\n")
            for r in crud_results:
                f.write("#### CRUD#{i:02d}\n\n".format(i=r["idx"]))
                f.write("> {c}\n\n".format(c=r["content"]))
                for step_name, step_data in r["steps"].items():
                    ok_flag = step_data.get("ok", step_data.get("entity_found", not step_data.get("still_found", True)))
                    ms = step_data.get("ms", 0)
                    f.write("- **{s}**: {tag} {ms}\n".format(
                        s=step_name,
                        tag="✅" if ok_flag else "❌",
                        ms=fmt_ms(ms),
                    ))
                    if step_data.get("per_dim_counts"):
                        f.write("  - 维度: {d}\n".format(d=step_data["per_dim_counts"]))
                f.write("\n")

    log("\n  📄 报告已写入: {path}".format(path=report_path))


# ──────────────────────────────────────────────────────────────────
# Main entry point
# ──────────────────────────────────────────────────────────────────
async def main():
    import httpx

    argv = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = {a for a in sys.argv[1:] if a.startswith("--")}
    mode = argv[0] if argv else "all"
    probe_layers = "--probe-layers" in flags

    total_mem = total_memory_count()
    log("=" * 70)
    log("  🚀 Massive Recall Timing Test v7")
    log("  模式: {m}".format(m=mode))
    log("  命名空间: {ns}".format(ns=NAMESPACE))
    log("  记忆数: {n} ({c}分类)".format(n=total_mem, c=len(MEMORIES)))
    log("  查询数: {n} + CRUD {cr}".format(n=len(QUERIES), cr=len(CRUD_TEST_ITEMS)))
    if probe_layers:
        log("  选项: --probe-layers")
    log("=" * 70)

    client = httpx.AsyncClient(base_url=BASE_URL, timeout=REQUEST_TIMEOUT)
    headers = await do_auth(client)
    await do_health_check(client)

    write_results: List[Dict[str, Any]] = []
    write_by_category: Dict[str, Dict[str, Any]] = {}
    recall_results: List[Dict[str, Any]] = []
    dimension_matrix: List[Dict[str, Any]] = []
    crud_results: List[Dict[str, Any]] = []

    # Phase 1
    if mode in ("write", "all"):
        write_results, write_by_category = await do_write(client, headers)

    # Phase 2
    if mode in ("recall", "all"):
        recall_results, dimension_matrix = await do_recall(client, headers)

    # Layer probe (optional)
    if probe_layers and mode in ("recall", "all"):
        await do_layer_probe(client, headers)

    # Phase 3
    if mode in ("crud", "all"):
        crud_results = await do_crud(client, headers)

    # Phase 4
    await do_stats(
        write_results, write_by_category,
        recall_results, dimension_matrix,
        crud_results,
    )

    await client.aclose()
    log("\n  ✅ ALL PHASES COMPLETE.")


if __name__ == "__main__":
    asyncio.run(main())
