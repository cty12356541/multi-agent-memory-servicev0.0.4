#!/usr/bin/env python3
"""
Ultra depth benchmark: large corpus (default 600k Han chars), 400 NL action modifiers,
100× Create / 100× Read / 100× Update / 100× Delete per tier (default: long only).

Streams every request to stderr by default (true SSE). Run with unbuffered Python:

  python -u scripts/benchmarks/run_ultra_depth_benchmark.py --base-url http://127.0.0.1:8000

Smoke:

  python -u scripts/benchmarks/run_ultra_depth_benchmark.py --smoke
"""
from __future__ import annotations

import argparse
import concurrent.futures
import importlib.util
import json
import os
import statistics
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from bench_db_evidence import three_store_evidence

_SCRIPT_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _SCRIPT_DIR.parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

_spec_mega = importlib.util.spec_from_file_location(
    "mega_bm",
    _SCRIPT_DIR / "run_mega_crud_benchmark.py",
)
_mega = importlib.util.module_from_spec(_spec_mega)
assert _spec_mega.loader
_spec_mega.loader.exec_module(_mega)


def _build_action_phrase_pool(size: int = 400) -> List[str]:
    seeds = [
        "务必准确",
        "仅限本工作区",
        "需写回记忆",
        "不要与干扰项混淆",
        "保留 run_id 线索",
        "可审计",
        "用于后续检索",
        "结构化优先",
        "标注失效语义",
        "短句确认",
    ]
    out: List[str] = []
    for i in range(size):
        out.append(f"{seeds[i % len(seeds)]}（动作#{i + 1}）")
    return out


def _fmt_implicit_token(s: str, *, run_id: str, run_suffix: str) -> str:
    return (s or "").replace("{run_id}", run_id).replace("{run_suffix}", run_suffix)


def _implicit_probe_once(
    *,
    base_url: str,
    run_id: str,
    run_suffix: str,
    meta: Dict[str, Any],
    corpus_ws: str,
    corpus_sess: str,
    timeout: float,
    graph_id: str,
    p: Dict[str, Any],
    placement: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], bool]:
    """Single implicit-graph probe (read-only on corpus workspace)."""
    agent = str(meta.get("agent_name") or "mega-benchmark-agent")
    tk_read = str(meta.get("token_read") or "tk_read")
    pid = str(p.get("probe_id") or "probe")
    q = _fmt_implicit_token(str(p.get("question") or ""), run_id=run_id, run_suffix=run_suffix)
    exp = [_fmt_implicit_token(str(x), run_id=run_id, run_suffix=run_suffix) for x in (p.get("expected_terms") or [])]
    forb = [_fmt_implicit_token(str(x), run_id=run_id, run_suffix=run_suffix) for x in (p.get("forbidden_terms") or [])]
    max_chars = p.get("max_answer_chars")
    max_c: Optional[int] = None
    if max_chars is not None:
        try:
            max_c = int(max_chars)
        except (TypeError, ValueError):
            max_c = None
    body = {
        "agent_name": agent,
        "token_key": tk_read,
        "request": q,
        "workspace_id": corpus_ws,
        "session_id": corpus_sess,
        "task_id": f"ultra-implicit-probe-{graph_id}-{pid}-{int(time.time() * 1000) % 1_000_000_000}",
        "write_back": False,
        "dry_run": False,
    }
    out = _mega._post(base_url, body, timeout, stream=False, label=f"[implicit/probe/{graph_id}/{pid}] ")
    blob = _mega._text_blob(out.get("json") or {})
    blob_l = blob.lower()
    terms_ok = all((e or "").lower() in blob_l for e in exp if e)
    bad = any((f or "").lower() in blob_l for f in forb if f)
    over = bool(max_c is not None and len(blob) > max_c)
    rep = float(_mega._text_repetition_rate(blob))
    ok = bool(out.get("status") == 200 and terms_ok and not bad and not over)
    row: Dict[str, Any] = {
        "graph_id": graph_id,
        "probe_id": pid,
        "status": out.get("status", 0),
        "elapsed_ms": out.get("elapsed_ms", 0),
        "passed": ok,
        "expected_terms_ok": terms_ok,
        "forbidden_hit": bad,
        "overthinking_len_violation": over,
        "answer_chars": len(blob),
        "repetition_rate": round(rep, 4),
        "answer_excerpt": blob[:400],
    }
    if placement:
        row["placement"] = placement
    return row, ok


def _ingest_implicit_logic_graphs(
    *,
    base_url: str,
    run_id: str,
    run_suffix: str,
    data: Dict[str, Any],
    meta: Dict[str, Any],
    corpus_ws: str,
    corpus_sess: str,
    stream: bool,
    timeout: float,
    retries: int,
) -> List[Dict[str, Any]]:
    """Write narrative-only fragments; truth graph exists only in evaluator JSON, not in prompts."""
    agent = str(meta.get("agent_name") or "mega-benchmark-agent")
    tk_rw = str(meta.get("token_rw") or "tk_rw")
    graphs: List[Dict[str, Any]] = list(data.get("implicit_logic_graphs") or [])
    out: List[Dict[str, Any]] = []
    for g in graphs:
        gid = str(g.get("graph_id") or "implicit")
        frags = g.get("narrative_fragments") or []
        parts = [_fmt_implicit_token(str(x), run_id=run_id, run_suffix=run_suffix) for x in frags]
        text = "\n\n".join(p for p in parts if p.strip())
        if not text.strip():
            continue
        preamble = (
            f"〔隐性逻辑评测叙事｜graph_id={gid}｜run_id={run_id}〕\n"
            "下列段落为同一业务上下文的备忘摘录，请写入记忆以便后续问答检索。"
            "不要显式构建图数据库说明，不要输出三元组模板；仅按自然语言理解保存要点。\n\n"
        )
        full_text = preamble + text
        body = {
            "agent_name": agent,
            "token_key": tk_rw,
            "request": full_text,
            "workspace_id": corpus_ws,
            "session_id": corpus_sess,
            "task_id": f"ultra-implicit-narrative-{gid}",
            "write_back": True,
            "dry_run": False,
        }
        last = _mega._post(base_url, body, timeout, stream=stream, label=f"[implicit/ingest/{gid}] ")
        for _ in range(max(0, retries)):
            if last["status"] == 200:
                break
            time.sleep(0.5)
            last = _mega._post(base_url, body, timeout, stream=stream, label=f"[implicit/ingest/{gid}] ")
        out.append(
            {
                "graph_id": gid,
                "chars": len(full_text),
                "status": last.get("status", 0),
                "elapsed_ms": last.get("elapsed_ms", 0),
            }
        )
        print(
            f"[IMPLICIT][ingest] graph={gid} chars={len(full_text)} status={last.get('status', 0)}",
            file=sys.stderr,
            flush=True,
        )
    return out


def _run_implicit_logic_probes(
    *,
    base_url: str,
    run_id: str,
    run_suffix: str,
    data: Dict[str, Any],
    meta: Dict[str, Any],
    corpus_ws: str,
    corpus_sess: str,
    timeout: float,
) -> Dict[str, Any]:
    graphs: List[Dict[str, Any]] = list(data.get("implicit_logic_graphs") or [])
    graph_results: List[Dict[str, Any]] = []
    probes_total = 0
    probes_passed = 0
    overthinking_violations = 0
    forbidden_hits = 0

    for g in graphs:
        gid = str(g.get("graph_id") or "implicit")
        probe_rows: List[Dict[str, Any]] = []
        for p in g.get("probes") or []:
            probes_total += 1
            pid = str(p.get("probe_id") or "probe")
            row, ok = _implicit_probe_once(
                base_url=base_url,
                run_id=run_id,
                run_suffix=run_suffix,
                meta=meta,
                corpus_ws=corpus_ws,
                corpus_sess=corpus_sess,
                timeout=timeout,
                graph_id=gid,
                p=p,
                placement={"anchor": "post_crud"},
            )
            pr = {k: v for k, v in row.items() if k != "graph_id"}
            probe_rows.append(pr)
            if row.get("forbidden_hit"):
                forbidden_hits += 1
            if row.get("overthinking_len_violation"):
                overthinking_violations += 1
            if ok:
                probes_passed += 1
            print(
                f"[IMPLICIT][probe] graph={gid} probe={pid} passed={ok} chars={row.get('answer_chars', 0)} rep={row.get('repetition_rate', 0):.3f}",
                file=sys.stderr,
                flush=True,
            )
        graph_results.append({"graph_id": gid, "probes": probe_rows})

    return {
        "workspace_id": corpus_ws,
        "session_id": corpus_sess,
        "graphs": graph_results,
        "summary": {
            "probes_total": probes_total,
            "probes_passed": probes_passed,
            "overthinking_violations": overthinking_violations,
            "forbidden_hits": forbidden_hits,
        },
    }


def _heatmap_bump(
    matrix: Dict[str, Dict[str, Dict[str, int]]], row: str, col: str, *, passed: bool
) -> None:
    cell = matrix.setdefault(row, {}).setdefault(col, {"fired": 0, "passed": 0})
    cell["fired"] += 1
    if passed:
        cell["passed"] += 1


def _mid_crud_phase_coverage_ok(
    matrix: Dict[str, Dict[str, Dict[str, int]]],
    graph_ids: List[str],
) -> Tuple[bool, str]:
    """Each implicit graph must have at least one mid-CRUD probe fire in create/read/update/delete."""
    phases = ("create", "read", "update", "delete")
    for gid in graph_ids:
        row = matrix.get(gid) or {}
        for ph in phases:
            n = int((row.get(ph) or {}).get("fired", 0))
            if n < 1:
                return (
                    False,
                    f"missing mid-CRUD fires: graph_id={gid} phase={ph}. "
                    "Try --crud-probe-every-ops 1 for smoke, or choose N with gcd(N,4)==1 so triggers "
                    "rotate across phases (avoid N divisible by 4 only).",
                )
    return True, ""


def _build_probe_placement_heatmap(
    *,
    ingest_interleave: List[Dict[str, Any]],
    mid_crud_matrix: Dict[str, Dict[str, Dict[str, int]]],
    implicit_post: Dict[str, Any],
) -> Dict[str, Any]:
    """Rows ≈ 语义树(graph) + ingest 通用探针；列 ≈ 阶段（ingest / CRUD 四分位 / post_crud）。"""
    cols = ["ingest", "create", "read", "update", "delete", "post_crud"]
    matrix: Dict[str, Dict[str, Dict[str, int]]] = {}
    row_ing = "_ingest_interleave"
    for ev in ingest_interleave:
        ok = int(ev.get("status") or 0) == 200
        _heatmap_bump(matrix, row_ing, "ingest", passed=ok)
    for gid, phases in mid_crud_matrix.items():
        for ph, cell in phases.items():
            if ph not in ("create", "read", "update", "delete"):
                continue
            cur = matrix.setdefault(gid, {}).setdefault(ph, {"fired": 0, "passed": 0})
            cur["fired"] += int(cell.get("fired", 0))
            cur["passed"] += int(cell.get("passed", 0))
    if isinstance(implicit_post, dict) and not implicit_post.get("skipped"):
        for block in implicit_post.get("graphs") or []:
            gid = str(block.get("graph_id") or "implicit")
            for pr in block.get("probes") or []:
                ok = bool(pr.get("passed"))
                _heatmap_bump(matrix, gid, "post_crud", passed=ok)
    graph_rows = sorted({k for k in matrix if k not in (row_ing,)})
    rows = [row_ing] + graph_rows
    lines = ["", "Probe placement heatmap (passed/fired; '.' = no fire)", ""]
    header = "".join(f"{c:>12}" for c in cols)
    lines.append(f"{'':16}{header}")
    for r in rows:
        cells = []
        for c in cols:
            cell = (matrix.get(r) or {}).get(c) or {"fired": 0, "passed": 0}
            f = int(cell.get("fired", 0))
            p = int(cell.get("passed", 0))
            cells.append(f"{p}/{f}" if f else ".")
        row_label = (r[:14] + "..") if len(r) > 16 else r
        lines.append(f"{row_label:16}" + "".join(f"{x:>12}" for x in cells))
    return {
        "columns": cols,
        "rows": rows,
        "matrix": matrix,
        "ascii": "\n".join(lines),
    }


class _MidCrudImplicitPlacement:
    """While tier workspaces undergo CRUD, re-probe corpus (implicit trees) on a global op cadence."""

    def __init__(
        self,
        *,
        every_ops: int,
        graphs: List[Dict[str, Any]],
        base_url: str,
        run_id: str,
        run_suffix: str,
        meta: Dict[str, Any],
        corpus_ws: str,
        corpus_sess: str,
        timeout: float,
        events_cap: int = 800,
    ) -> None:
        self.every_ops = max(0, int(every_ops))
        self.graphs = graphs
        self.base_url = base_url
        self.run_id = run_id
        self.run_suffix = run_suffix
        self.meta = meta
        self.corpus_ws = corpus_ws
        self.corpus_sess = corpus_sess
        self.timeout = timeout
        self.events_cap = max(10, int(events_cap))
        self._lock = threading.Lock()
        self.global_ops = 0
        self.matrix: Dict[str, Dict[str, Dict[str, int]]] = {}
        self.mid_crud_failures = 0
        self.mid_crud_fires = 0
        self.events: List[Dict[str, Any]] = []

    def on_after_op(self, *, tier: str, slot: int, phase: str) -> None:
        if self.every_ops <= 0 or not self.graphs:
            return
        with self._lock:
            self.global_ops += 1
            go = self.global_ops
        if go % self.every_ops != 0:
            return
        for g in self.graphs:
            gid = str(g.get("graph_id") or "implicit")
            for p in g.get("probes") or []:
                pid = str(p.get("probe_id") or "probe")
                placement = {
                    "anchor": "during_crud",
                    "global_op_index": go,
                    "tier": tier,
                    "slot": int(slot),
                    "phase": phase,
                }
                row, ok = _implicit_probe_once(
                    base_url=self.base_url,
                    run_id=self.run_id,
                    run_suffix=self.run_suffix,
                    meta=self.meta,
                    corpus_ws=self.corpus_ws,
                    corpus_sess=self.corpus_sess,
                    timeout=self.timeout,
                    graph_id=gid,
                    p=p,
                    placement=placement,
                )
                ph = phase if phase in ("create", "read", "update", "delete") else "read"
                ev = {k: v for k, v in row.items() if k != "answer_excerpt"}
                with self._lock:
                    self.mid_crud_fires += 1
                    if not ok:
                        self.mid_crud_failures += 1
                    _heatmap_bump(self.matrix, gid, ph, passed=ok)
                    if len(self.events) < self.events_cap:
                        self.events.append(ev)
                print(
                    f"[IMPLICIT][mid-crud] go={go} graph={gid} probe={pid} phase={phase} passed={ok}",
                    file=sys.stderr,
                    flush=True,
                )


def _run_corpus_phase(
    *,
    base_url: str,
    run_id: str,
    rsfx: str,
    data: Dict[str, Any],
    effective_target_chars: int,
    stream: bool,
    timeout: float,
    retries: int,
    skip_noise: bool,
    skip_balanced: bool,
    ingest_workers: int,
    interleave_every: int,
    interleave_timeout: float,
    progress_cb: Optional[Callable[[Dict[str, Any]], None]] = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], int, int, List[Dict[str, Any]]]:
    meta = data.get("meta") or {}
    noise_cfg = data.get("noise_ingest") or {}
    balanced_list: List[Dict[str, Any]] = [] if skip_balanced else list(data.get("balanced_long_term_ingests") or [])
    shard_chars = int(meta.get("noise_shard_target_chars") or 8000)
    shards_max = int(meta.get("noise_shards_max") or 400)
    noise_between = max(1, int(meta.get("noise_shards_between_balanced", 3)))
    agent = str(meta.get("agent_name") or "mega-benchmark-agent")
    tk_rw = str(meta.get("token_rw") or "tk_rw")
    tk_read = str(meta.get("token_read") or "tk_read")

    corpus_ws = f"ultra-corpus-ws-{run_id}"
    corpus_sess = f"ultra-corpus-sess-{run_id}"

    noise_records: List[Dict[str, Any]] = []
    ingest_interleave_records: List[Dict[str, Any]] = []
    balanced_records: List[Dict[str, Any]] = []
    total_chars = 0
    shard_idx = 0
    bal_cycle = 0
    noise_since_balanced = 0
    ingest_workers = max(1, int(ingest_workers))
    interleave_every = max(0, int(interleave_every))

    def ingest_balanced(item: Dict[str, Any], seq: int, tag: str) -> None:
        nonlocal total_chars
        cid = str(item.get("case_id") or f"bal-{seq}")
        shape = str(item.get("shape") or "unknown")
        min_c = int(item.get("min_chars_for_ingest") or 0)
        tmpl = str(item.get("ingest_template") or "")
        core = tmpl.replace("{run_id}", run_id).replace("{run_suffix}", rsfx).replace("{seq}", str(seq))
        text = _mega._pad_ingest_to_min_chars(core, min_c, run_id, seq, noise_cfg)
        body = {
            "agent_name": agent,
            "token_key": tk_rw,
            "request": text,
            "workspace_id": corpus_ws,
            "session_id": corpus_sess,
            "task_id": f"ultra-bal-{cid}-{seq}",
            "write_back": True,
            "dry_run": False,
        }
        last = _mega._post(base_url, body, timeout, stream=stream, label=f"[corpus/{tag}/{cid}] ")
        for _ in range(max(0, retries)):
            if last["status"] == 200:
                break
            time.sleep(0.5)
            last = _mega._post(base_url, body, timeout, stream=stream, label=f"[corpus/{tag}/{cid}] ")
        balanced_records.append(
            {
                "case_id": cid,
                "shape": shape,
                "chars": len(text),
                "status": last["status"],
                "elapsed_ms": last["elapsed_ms"],
            }
        )
        total_chars += len(text)
        print(
            f"[CORPUS][{tag}] case={cid} shape={shape} chars={len(text)} status={last['status']} total_chars={total_chars}/{effective_target_chars}",
            file=sys.stderr,
            flush=True,
        )
        if progress_cb:
            progress_cb(
                {
                    "stage": "corpus_ingest",
                    "kind": tag,
                    "total_chars": total_chars,
                    "target_chars": effective_target_chars,
                    "noise_shards": len(noise_records),
                    "balanced_ingests": len(balanced_records),
                }
            )

    if not skip_noise:
        while total_chars < effective_target_chars and shard_idx < shards_max:
            if balanced_list and noise_since_balanced >= noise_between:
                item = balanced_list[bal_cycle % len(balanced_list)]
                ingest_balanced(item, bal_cycle, "balanced")
                bal_cycle += 1
                noise_since_balanced = 0
                if total_chars >= effective_target_chars:
                    break
            batch_size = min(ingest_workers, shards_max - shard_idx)
            batch_indices = list(range(shard_idx, shard_idx + batch_size))

            def send_noise(si: int) -> Dict[str, Any]:
                text = _mega._build_noise_shard(run_id, si, noise_cfg, shard_chars)
                body = {
                    "agent_name": agent,
                    "token_key": tk_rw,
                    "request": text,
                    "workspace_id": corpus_ws,
                    "session_id": corpus_sess,
                    "task_id": f"ultra-noise-{si}",
                    "write_back": True,
                    "dry_run": False,
                }
                last = _mega._post(base_url, body, timeout, stream=stream, label=f"[corpus/noise#{si}] ")
                for _ in range(max(0, retries)):
                    if last["status"] == 200:
                        break
                    time.sleep(0.5)
                    last = _mega._post(base_url, body, timeout, stream=stream, label=f"[corpus/noise#{si}] ")
                return {"shard": si, "chars": len(text), "status": last["status"], "elapsed_ms": last["elapsed_ms"]}

            if batch_size == 1:
                recs = [send_noise(batch_indices[0])]
            else:
                with concurrent.futures.ThreadPoolExecutor(max_workers=batch_size) as ex:
                    futs = [ex.submit(send_noise, si) for si in batch_indices]
                    recs = [f.result() for f in concurrent.futures.as_completed(futs)]

            recs.sort(key=lambda x: int(x["shard"]))
            for rec in recs:
                noise_records.append(rec)
                total_chars += int(rec["chars"])
                noise_since_balanced += 1
                shard_idx = int(rec["shard"]) + 1
                print(
                    f"[CORPUS][noise] shard={rec['shard']} chars={rec['chars']} status={rec['status']} total_chars={total_chars}/{effective_target_chars}",
                    file=sys.stderr,
                    flush=True,
                )
                if progress_cb:
                    progress_cb(
                        {
                            "stage": "corpus_ingest",
                            "kind": "noise",
                            "total_chars": total_chars,
                            "target_chars": effective_target_chars,
                            "noise_shards": len(noise_records),
                            "balanced_ingests": len(balanced_records),
                        }
                    )
                if interleave_every > 0 and (len(noise_records) % interleave_every == 0):
                    probe = {
                        "agent_name": agent,
                        "token_key": tk_read,
                        "request": f"仅回读检查：当前run_id={run_id}是否已有写入痕迹？请简短回答。",
                        "workspace_id": corpus_ws,
                        "session_id": corpus_sess,
                        "task_id": f"ultra-interleave-probe-{len(noise_records)}",
                        "write_back": False,
                        "dry_run": False,
                    }
                    p = _mega._post(base_url, probe, interleave_timeout, stream=False, label="[interleave/probe] ")
                    ingest_interleave_records.append(
                        {
                            "after_noise_shards": len(noise_records),
                            "noise_shard_index": int(rec["shard"]),
                            "status": int(p.get("status") or 0),
                            "elapsed_ms": int(p.get("elapsed_ms") or 0),
                        }
                    )
                    print(
                        f"[INTERLEAVE][probe] after_shards={len(noise_records)} status={p['status']} elapsed_ms={p['elapsed_ms']}",
                        file=sys.stderr,
                        flush=True,
                    )
                    if progress_cb:
                        progress_cb(
                            {
                                "stage": "corpus_ingest",
                                "kind": "interleave_probe",
                                "total_chars": total_chars,
                                "target_chars": effective_target_chars,
                                "noise_shards": len(noise_records),
                                "balanced_ingests": len(balanced_records),
                                "interleave_probe_status": p.get("status", 0),
                                "interleave_probe_elapsed_ms": p.get("elapsed_ms", 0),
                            }
                        )
                if total_chars >= effective_target_chars:
                    break

    if balanced_list and not skip_balanced:
        seen = {r["case_id"] for r in balanced_records}
        catch = bal_cycle
        for item in balanced_list:
            cid = str(item.get("case_id") or "")
            if cid and cid not in seen:
                ingest_balanced(item, catch, "catchup")
                catch += 1
                seen.add(cid)

    return noise_records, balanced_records, total_chars, shard_idx, ingest_interleave_records


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Ultra depth: 600k chars corpus + 400 action phrases + 100× each CRUD op per tier"
    )
    ap.add_argument("--base-url", default=os.environ.get("E2E_BASE_URL", "http://127.0.0.1:8000").rstrip("/"))
    ap.add_argument(
        "--dataset",
        default=str(_REPO_ROOT / "tests" / "e2e" / "data" / "mega_crud_dataset.json"),
    )
    ap.add_argument("--target-chars", type=int, default=600_000, help="Corpus ingest character target")
    ap.add_argument("--per-op-repeats", type=int, default=100, help="Each of create/read/update/delete per tier")
    ap.add_argument("--phrase-pool-size", type=int, default=400, help="NL modifier pool size")
    ap.add_argument("--tiers", default="long", help="Comma tiers: short,mid,long (each gets per-op repeats)")
    ap.add_argument("--timeout", type=float, default=180.0)
    ap.add_argument("--retries", type=int, default=1)
    ap.add_argument("--sleep-after-ingest", type=float, default=3.0)
    ap.add_argument("--skip-noise", action="store_true")
    ap.add_argument("--skip-balanced", action="store_true")
    ap.add_argument("--no-stream", action="store_true", help="Disable SSE (default is streaming on)")
    ap.add_argument(
        "--parallel-workers",
        type=int,
        default=1,
        help="Parallel CRUD slot workers (each worker runs create/read/update/delete sequentially)",
    )
    ap.add_argument("--ingest-workers", type=int, default=1, help="Parallel workers for corpus noise ingestion")
    ap.add_argument(
        "--interleave-every",
        type=int,
        default=0,
        help="Run one probe test after every N noise shards during ingestion (0 disables)",
    )
    ap.add_argument(
        "--interleave-timeout",
        type=float,
        default=30.0,
        help="Timeout seconds for interleave probe requests",
    )
    ap.add_argument(
        "--smoke",
        action="store_true",
        help="Small run: target_chars=8000, per_op_repeats=2, phrase_pool_size=20",
    )
    ap.add_argument("--report-json", default="reports/ultra_depth_benchmark_latest.json")
    ap.add_argument("--report-md", default="reports/ultra_depth_benchmark_latest.md")
    ap.add_argument(
        "--progress-json",
        default="ai_optimization_loop/data/round_progress_latest.json",
        help="Real-time progress snapshot file path",
    )
    ap.add_argument(
        "--progress-every",
        type=int,
        default=25,
        help="Flush progress JSON every N completed CRUD ops",
    )
    ap.add_argument(
        "--skip-implicit-graphs",
        action="store_true",
        help="Disable implicit_logic_graphs narrative ingest and post-CRUD probes from dataset",
    )
    ap.add_argument(
        "--crud-probe-every-ops",
        type=int,
        default=0,
        help=(
            "After every N completed CRUD HTTP ops (global, all tiers), re-run all implicit_logic_graph "
            "probes read-only on the corpus workspace (0=off). Records probe_placement_heatmap; any mid-CRUD "
            "probe failure fails the run when this is enabled."
        ),
    )
    ap.add_argument(
        "--require-heatmap-crud-coverage",
        action="store_true",
        help=(
            "Hard gate: each implicit_logic_graph must have mid-CRUD probe fires in all four phases "
            "(create/read/update/delete). Requires --crud-probe-every-ops>=1 and implicit graphs enabled. "
            "Exit 1 if unsatisfied (e.g. --crud-probe-every-ops aligned so triggers never hit a phase)."
        ),
    )
    args = ap.parse_args()

    if args.smoke:
        args.target_chars = 8000
        args.per_op_repeats = 2
        args.phrase_pool_size = 20

    if bool(args.require_heatmap_crud_coverage):
        if bool(args.skip_implicit_graphs):
            print(
                "[ULTRA] --require-heatmap-crud-coverage conflicts with --skip-implicit-graphs",
                file=sys.stderr,
            )
            return 2
        if int(args.crud_probe_every_ops) <= 0:
            print(
                "[ULTRA] --require-heatmap-crud-coverage requires --crud-probe-every-ops >= 1",
                file=sys.stderr,
            )
            return 2

    stream = not args.no_stream
    # Force UTF-8 console output on Windows to avoid mojibake.
    for io in (sys.stdout, sys.stderr):
        try:
            io.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    dataset_path = Path(args.dataset)
    data = json.loads(dataset_path.read_text(encoding="utf-8"))
    meta = data.get("meta") or {}
    golden_cases: List[Dict[str, Any]] = list(data.get("golden_cases") or [])
    tier_filter = {t.strip() for t in args.tiers.split(",") if t.strip()}
    tiers_use = [c for c in golden_cases if c.get("tier") in tier_filter]
    if not tiers_use:
        print("No golden_cases for tiers " + str(tier_filter), file=sys.stderr)
        return 2

    agent = str(meta.get("agent_name") or "mega-benchmark-agent")
    tk_rw = str(meta.get("token_rw") or "tk_rw")
    tk_read = str(meta.get("token_read") or "tk_read")

    phrases = _build_action_phrase_pool(args.phrase_pool_size)
    n = args.per_op_repeats

    pre = _mega._preflight(args.base_url, min(args.timeout, 20.0))
    if not pre.get("ok"):
        print(json.dumps({"success": False, "preflight": pre}, indent=2))
        return 1

    run_id = f"ultra-{int(time.time())}-{uuid.uuid4().hex[:8]}"
    rsfx = _mega._run_suffix(run_id)

    print(
        f"\n[ULTRA] run_id={run_id} target_chars={args.target_chars} "
        f"per_op={n} tiers={tier_filter} stream={stream}\n",
        file=sys.stderr,
        flush=True,
    )

    progress_every = max(1, int(args.progress_every))
    progress_path = Path(args.progress_json)
    progress_path.parent.mkdir(parents=True, exist_ok=True)

    def write_progress(payload: Dict[str, Any]) -> None:
        snap = {
            "run_id": run_id,
            "timestamp": int(time.time()),
            "base_url": args.base_url,
            "target_chars_requested": int(args.target_chars),
            "per_op_repeats": n,
            "tiers": list(tier_filter),
        }
        snap.update(payload or {})
        progress_path.write_text(json.dumps(snap, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    noise_records, balanced_records, total_chars, _, ingest_interleave_records = _run_corpus_phase(
        base_url=args.base_url,
        run_id=run_id,
        rsfx=rsfx,
        data=data,
        effective_target_chars=int(args.target_chars),
        stream=stream,
        timeout=args.timeout,
        retries=int(args.retries),
        skip_noise=bool(args.skip_noise),
        skip_balanced=bool(args.skip_balanced),
        ingest_workers=int(args.ingest_workers),
        interleave_every=int(args.interleave_every),
        interleave_timeout=float(args.interleave_timeout),
        progress_cb=write_progress,
    )

    write_progress(
        {
            "stage": "corpus_done",
            "total_chars": total_chars,
            "noise_shards": len(noise_records),
            "balanced_ingests": len(balanced_records),
        }
    )

    corpus_ws = f"ultra-corpus-ws-{run_id}"
    corpus_sess = f"ultra-corpus-sess-{run_id}"
    implicit_ingests: List[Dict[str, Any]] = []
    if not bool(args.skip_implicit_graphs) and data.get("implicit_logic_graphs"):
        implicit_ingests = _ingest_implicit_logic_graphs(
            base_url=args.base_url,
            run_id=run_id,
            run_suffix=rsfx,
            data=data,
            meta=meta,
            corpus_ws=corpus_ws,
            corpus_sess=corpus_sess,
            stream=stream,
            timeout=args.timeout,
            retries=int(args.retries),
        )
        write_progress(
            {
                "stage": "implicit_narratives_ingested",
                "implicit_graphs": len(implicit_ingests),
                "implicit_ingest_statuses": [x.get("status") for x in implicit_ingests],
            }
        )

    if args.sleep_after_ingest > 0:
        time.sleep(args.sleep_after_ingest)

    mid_crud_placement: Optional[_MidCrudImplicitPlacement] = None
    if (
        not bool(args.skip_implicit_graphs)
        and data.get("implicit_logic_graphs")
        and int(args.crud_probe_every_ops) > 0
    ):
        mid_crud_placement = _MidCrudImplicitPlacement(
            every_ops=int(args.crud_probe_every_ops),
            graphs=list(data.get("implicit_logic_graphs") or []),
            base_url=args.base_url,
            run_id=run_id,
            run_suffix=rsfx,
            meta=meta,
            corpus_ws=corpus_ws,
            corpus_sess=corpus_sess,
            timeout=min(float(args.timeout), 120.0),
        )

    op_lat: Dict[str, List[int]] = {"create": [], "read": [], "update": [], "delete": []}
    op_ok: Dict[str, int] = {"create": 0, "read": 0, "update": 0, "delete": 0}
    trace_samples: List[Dict[str, int]] = []
    failures: List[Dict[str, Any]] = []
    llm_calls_samples: List[int] = []
    prompt_tokens_samples: List[int] = []
    completion_tokens_samples: List[int] = []
    total_tokens_samples: List[int] = []
    output_chars_samples: List[int] = []
    repetition_rate_samples: List[float] = []
    lexical_diversity_samples: List[float] = []

    roots = ["Lyra", "Aquila", "Orion", "Nova", "Helios", "Phoenix"]

    def run_slot(
        gc: Dict[str, Any], slot: int, placement: Optional[_MidCrudImplicitPlacement]
    ) -> Dict[str, Any]:
        tier = str(gc["tier"])
        case_id = str(gc["case_id"])
        th = _mega._tier_hint(tier)
        slot_failures: List[Dict[str, Any]] = []
        slot_timings: List[Dict[str, int]] = []
        slot_lat: Dict[str, int] = {}
        slot_ok: Dict[str, int] = {"create": 0, "read": 0, "update": 0, "delete": 0}
        slot_obs: List[Dict[str, Any]] = []

        try:
            phrase = phrases[slot % len(phrases)]
            root = roots[slot % len(roots)]
            old_code = f"UL-{tier[:1].upper()}-{rsfx}-{slot:04d}-O"
            new_code = f"UL-{tier[:1].upper()}-{rsfx}-{slot:04d}-N"
            entity = f"{root}-svc-{slot:04d}"
            distractor_a = f"{root}-DECOY-A-{slot:04d}"
            distractor_b = f"{root}-DECOY-B-{slot:04d}"
            ws = f"ultra-{tier}-ws-{run_id}-{slot:04d}"
            sess = f"ultra-{tier}-sess-{run_id}-{slot:04d}"
            task = f"{case_id}-s{slot:04d}"
            nt = str(gc.get("needle_fact") or "")
            needle_fact = nt.format(run_id=run_id, run_suffix=rsfx) if nt else ""

            def fmt(tmpl: str) -> str:
                return _mega._format_case_templates(
                    tmpl,
                    run_id=run_id,
                    case_id=case_id,
                    entity=entity,
                    old_code=old_code,
                    new_code=new_code,
                    tier_hint=th,
                    needle_fact=needle_fact,
                    distractor_a=distractor_a,
                    distractor_b=distractor_b,
                ) + f" {phrase}"

            create_req = fmt(str(gc["create_template"]))
            read_req = fmt(str(gc["read_template"]))
            update_req = fmt(str(gc["update_template"]))
            delete_req = fmt(str(gc["delete_template"]))

            def one(op: str, req: str, token: str, wb: bool) -> Dict[str, Any]:
                print(f"[ULTRA][{tier}][{op}] {slot + 1}/{n}", file=sys.stderr, flush=True)
                body = {
                    "agent_name": agent,
                    "token_key": token,
                    "request": req,
                    "workspace_id": ws,
                    "session_id": sess,
                    "task_id": task,
                    "write_back": wb,
                    "dry_run": False,
                }
                out = _mega._post(
                    args.base_url,
                    body,
                    args.timeout,
                    stream=stream,
                    label=f"[{tier}/{op}/{slot}] ",
                )
                slot_lat[op] = int(out["elapsed_ms"])
                slot_timings.append(out.get("timing_ms") or {})
                if out.get("status") == 200:
                    slot_ok[op] = 1
                else:
                    slot_failures.append(
                        {
                            "tier": tier,
                            "slot": slot,
                            "op": op,
                            "status": out.get("status"),
                            "error": out.get("error"),
                        }
                    )
                slot_obs.append(
                    {
                        "llm_calls": int((out.get("llm_usage") or {}).get("llm_calls", 0)),
                        "prompt_tokens": int((out.get("llm_usage") or {}).get("prompt_tokens", 0)),
                        "completion_tokens": int((out.get("llm_usage") or {}).get("completion_tokens", 0)),
                        "total_tokens": int((out.get("llm_usage") or {}).get("total_tokens", 0)),
                        "output_chars": int(out.get("output_chars") or 0),
                        "repetition_rate": float(out.get("output_repetition_rate") or 0.0),
                        "lexical_diversity": float(out.get("output_lexical_diversity") or 0.0),
                    }
                )
                return out

            one("create", create_req, tk_rw, True)
            if placement:
                placement.on_after_op(tier=tier, slot=slot, phase="create")
            one("read", read_req, tk_read, False)
            if placement:
                placement.on_after_op(tier=tier, slot=slot, phase="read")
            one("update", update_req, tk_rw, True)
            if placement:
                placement.on_after_op(tier=tier, slot=slot, phase="update")
            one("delete", delete_req, tk_rw, True)
            if placement:
                placement.on_after_op(tier=tier, slot=slot, phase="delete")
        except Exception as e:
            slot_failures.append(
                {
                    "tier": tier,
                    "slot": slot,
                    "op": "slot_exception",
                    "status": 0,
                    "error": str(e),
                }
            )
        return {
            "lat": slot_lat,
            "ok": slot_ok,
            "timings": slot_timings,
            "failures": slot_failures,
            "obs": slot_obs,
        }

    tasks: List[tuple[Dict[str, Any], int]] = []
    for gc in tiers_use:
        for slot in range(n):
            tasks.append((gc, slot))

    if int(args.parallel_workers) <= 1:
        completed_ops = 0
        for gc, slot in tasks:
            r = run_slot(gc, slot, mid_crud_placement)
            for op, ms in r["lat"].items():
                op_lat[op].append(ms)
                completed_ops += 1
            for op, ok in r["ok"].items():
                op_ok[op] += ok
            trace_samples.extend(r["timings"])
            failures.extend(r["failures"])
            for o in r.get("obs", []):
                llm_calls_samples.append(int(o.get("llm_calls", 0)))
                prompt_tokens_samples.append(int(o.get("prompt_tokens", 0)))
                completion_tokens_samples.append(int(o.get("completion_tokens", 0)))
                total_tokens_samples.append(int(o.get("total_tokens", 0)))
                output_chars_samples.append(int(o.get("output_chars", 0)))
                repetition_rate_samples.append(float(o.get("repetition_rate", 0.0)))
                lexical_diversity_samples.append(float(o.get("lexical_diversity", 0.0)))
            if completed_ops % progress_every == 0:
                write_progress(
                    {
                        "stage": "crud_running",
                        "completed_crud_ops": completed_ops,
                        "total_crud_ops": len(tasks) * 4,
                        "http_200_ops": int(sum(op_ok.values())),
                        "failure_count": len(failures),
                    }
                )
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=int(args.parallel_workers)) as ex:
            futures = [ex.submit(run_slot, gc, slot, mid_crud_placement) for gc, slot in tasks]
            completed_ops = 0
            for f in concurrent.futures.as_completed(futures):
                r = f.result()
                for op, ms in r["lat"].items():
                    op_lat[op].append(ms)
                    completed_ops += 1
                for op, ok in r["ok"].items():
                    op_ok[op] += ok
                trace_samples.extend(r["timings"])
                failures.extend(r["failures"])
                for o in r.get("obs", []):
                    llm_calls_samples.append(int(o.get("llm_calls", 0)))
                    prompt_tokens_samples.append(int(o.get("prompt_tokens", 0)))
                    completion_tokens_samples.append(int(o.get("completion_tokens", 0)))
                    total_tokens_samples.append(int(o.get("total_tokens", 0)))
                    output_chars_samples.append(int(o.get("output_chars", 0)))
                    repetition_rate_samples.append(float(o.get("repetition_rate", 0.0)))
                    lexical_diversity_samples.append(float(o.get("lexical_diversity", 0.0)))
                if completed_ops % progress_every == 0:
                    write_progress(
                        {
                            "stage": "crud_running",
                            "completed_crud_ops": completed_ops,
                            "total_crud_ops": len(tasks) * 4,
                            "http_200_ops": int(sum(op_ok.values())),
                            "failure_count": len(failures),
                        }
                    )

    implicit_probes: Dict[str, Any] = {"skipped": True}
    if not bool(args.skip_implicit_graphs) and data.get("implicit_logic_graphs"):
        implicit_probes = _run_implicit_logic_probes(
            base_url=args.base_url,
            run_id=run_id,
            run_suffix=rsfx,
            data=data,
            meta=meta,
            corpus_ws=corpus_ws,
            corpus_sess=corpus_sess,
            timeout=min(float(args.timeout), 120.0),
        )
        write_progress(
            {
                "stage": "implicit_probes_done",
                "implicit_probe_summary": implicit_probes.get("summary", {}),
            }
        )

    probe_heatmap = _build_probe_placement_heatmap(
        ingest_interleave=ingest_interleave_records,
        mid_crud_matrix=mid_crud_placement.matrix if mid_crud_placement else {},
        implicit_post=implicit_probes,
    )
    mid_crud_snap: Optional[Dict[str, Any]] = None
    if mid_crud_placement:
        mid_crud_snap = {
            "enabled": True,
            "every_ops": mid_crud_placement.every_ops,
            "mid_crud_fires": mid_crud_placement.mid_crud_fires,
            "mid_crud_failures": mid_crud_placement.mid_crud_failures,
            "phase_matrix": mid_crud_placement.matrix,
            "events_sample": mid_crud_placement.events[:40],
        }

    graph_ids_cov = [
        str(g.get("graph_id") or "implicit") for g in (data.get("implicit_logic_graphs") or [])
    ]
    heatmap_coverage: Dict[str, Any] = {
        "required": bool(args.require_heatmap_crud_coverage),
        "satisfied": True,
        "detail": "",
    }
    if args.require_heatmap_crud_coverage:
        if not mid_crud_placement or mid_crud_placement.mid_crud_fires == 0:
            heatmap_coverage["satisfied"] = False
            heatmap_coverage["detail"] = (
                "no mid-CRUD implicit probe fires (need implicit_logic_graphs in dataset, "
                "non-zero CRUD ops, and working API)."
            )
        elif not graph_ids_cov:
            heatmap_coverage["satisfied"] = False
            heatmap_coverage["detail"] = "implicit_logic_graphs is empty"
        else:
            ok_cov, msg = _mid_crud_phase_coverage_ok(mid_crud_placement.matrix, graph_ids_cov)
            heatmap_coverage["satisfied"] = ok_cov
            heatmap_coverage["detail"] = msg

    db_primary = three_store_evidence(run_id)

    total_ops = n * len(tiers_use) * 4
    ok_ops = sum(op_ok.values())
    repeated_high_risk_count = sum(1 for x in repetition_rate_samples if x >= 0.5)
    empty_output_count = sum(1 for x in output_chars_samples if x <= 0)

    llm_observability = {
        "llm_calls_total": int(sum(llm_calls_samples)),
        "llm_calls_avg_per_request": round((sum(llm_calls_samples) / len(llm_calls_samples)), 4) if llm_calls_samples else 0.0,
        "tokens": {
            "prompt_total": int(sum(prompt_tokens_samples)),
            "completion_total": int(sum(completion_tokens_samples)),
            "total": int(sum(total_tokens_samples)),
            "avg_total_per_request": round((sum(total_tokens_samples) / len(total_tokens_samples)), 4) if total_tokens_samples else 0.0,
        },
        "output_chars": {
            "total": int(sum(output_chars_samples)),
            "avg_per_request": round((sum(output_chars_samples) / len(output_chars_samples)), 4) if output_chars_samples else 0.0,
            "p95_per_request": int(sorted(output_chars_samples)[min(len(output_chars_samples) - 1, int(len(output_chars_samples) * 0.95))]) if output_chars_samples else 0,
            "empty_output_rate": round((empty_output_count / len(output_chars_samples)), 4) if output_chars_samples else 0.0,
        },
        "overanalysis_risk": {
            "repetition_rate_avg": round(statistics.mean(repetition_rate_samples), 4) if repetition_rate_samples else 0.0,
            "repetition_rate_p95": round(sorted(repetition_rate_samples)[min(len(repetition_rate_samples) - 1, int(len(repetition_rate_samples) * 0.95))], 4) if repetition_rate_samples else 0.0,
            "high_repetition_ratio_over_0_5": round((repeated_high_risk_count / len(repetition_rate_samples)), 4) if repetition_rate_samples else 0.0,
            "lexical_diversity_avg": round(statistics.mean(lexical_diversity_samples), 4) if lexical_diversity_samples else 0.0,
        },
        "quality_signals": {
            "successful_http_ratio": round((ok_ops / total_ops), 4) if total_ops else 0.0,
            "failure_ratio": round((len(failures) / total_ops), 4) if total_ops else 0.0,
        },
    }

    summary = {
        "run_id": run_id,
        "base_url": args.base_url,
        "target_chars_requested": int(args.target_chars),
        "ingest_total_chars": total_chars,
        "noise_shards": len(noise_records),
        "balanced_ingests": len(balanced_records),
        "phrase_pool_size": len(phrases),
        "per_op_repeats": n,
        "tiers": list(tier_filter),
        "golden_case_ids": [str(c.get("case_id")) for c in tiers_use],
        "total_crud_ops": total_ops,
        "http_200_ops": ok_ops,
        "op_ok_counts": dict(op_ok),
        "latency_ms_by_op": {k: _mega._stats(v) for k, v in op_lat.items()},
        "latency_trace_ms_aggregated": _mega._merge_timing_stats(trace_samples),
        "db_checks": db_primary,
        "failures_sample": failures[:50],
        "failure_count": len(failures),
        "llm_observability": llm_observability,
        "streaming": stream,
        "parallel_workers": int(args.parallel_workers),
        "ingest_workers": int(args.ingest_workers),
        "interleave_every": int(args.interleave_every),
        "ingest_interleave_probes": ingest_interleave_records,
        "crud_probe_every_ops": int(args.crud_probe_every_ops),
        "mid_crud_implicit_probes": mid_crud_snap,
        "probe_placement_heatmap": probe_heatmap,
        "heatmap_crud_phase_coverage": heatmap_coverage,
        "smoke": bool(args.smoke),
        "implicit_logic_graph_ingests": implicit_ingests,
        "implicit_logic_graph_probes": implicit_probes,
    }

    ts = time.strftime("%Y%m%d_%H%M%S")
    rp = Path(args.report_json)
    rp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    stamped = rp.parent / f"ultra_depth_benchmark_{ts}.json"
    stamped.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    md = [
        "# Ultra depth benchmark",
        "",
        f"- run_id: `{run_id}`",
        f"- ingest chars: {total_chars} (target {args.target_chars})",
        f"- tiers: `{tier_filter}` × {n} slots × 4 ops = {total_ops} HTTP calls",
        f"- http_200_ops: {ok_ops}/{total_ops}",
        f"- phrase pool: {len(phrases)}",
        f"- streaming: {stream}",
        "",
        "## Latency by op (client ms)",
    ]
    for op, st in summary["latency_ms_by_op"].items():
        md.append(f"- {op}: n={int(st['count'])} avg={st['avg_ms']} p50={st['p50_ms']} p95={st['p95_ms']}")
    md += ["", "## DB checks", json.dumps(db_primary, ensure_ascii=False)]
    md += ["", "## Failures (max 50 in JSON)", f"- count: {len(failures)}"]
    if implicit_probes and not implicit_probes.get("skipped"):
        md += ["", "## Implicit logic graph probes", json.dumps(implicit_probes.get("summary", {}), ensure_ascii=False)]
    if probe_heatmap.get("ascii"):
        md += ["", "## Probe placement heatmap (passed/fired)", "```", probe_heatmap["ascii"], "```"]
    hc = summary.get("heatmap_crud_phase_coverage") or {}
    if hc.get("required"):
        md += [
            "",
            "## Heatmap CRUD phase coverage (hard gate)",
            f"- satisfied: `{hc.get('satisfied')}`",
            f"- detail: {hc.get('detail') or '(ok)'}",
        ]
    Path(args.report_md).write_text("\n".join(md) + "\n", encoding="utf-8")
    write_progress(
        {
            "stage": "done",
            "completed_crud_ops": total_ops,
            "total_crud_ops": total_ops,
            "http_200_ops": ok_ops,
            "failure_count": len(failures),
            "report_json": str(rp),
            "report_md": str(args.report_md),
        }
    )

    _stdout_skip = {
        "failures_sample",
        "ingest_interleave_probes",
        "probe_placement_heatmap",
        "mid_crud_implicit_probes",
    }
    stdout_summary = {k: v for k, v in summary.items() if k not in _stdout_skip}
    stdout_summary["ingest_interleave_probe_count"] = len(ingest_interleave_records)
    ph = summary.get("probe_placement_heatmap") or {}
    stdout_summary["probe_heatmap_matrix"] = ph.get("matrix")
    print(json.dumps(stdout_summary, indent=2, ensure_ascii=False))
    implicit_fail = False
    ip = summary.get("implicit_logic_graph_probes")
    if isinstance(ip, dict) and not ip.get("skipped"):
        ssum = ip.get("summary") or {}
        tot = int(ssum.get("probes_total") or 0)
        okp = int(ssum.get("probes_passed") or 0)
        if tot > 0 and okp < tot:
            implicit_fail = True
    mid_crud_fail = bool(mid_crud_placement and mid_crud_placement.mid_crud_failures > 0)
    heatmap_cov_fail = bool(
        args.require_heatmap_crud_coverage and not (heatmap_coverage.get("satisfied") is True)
    )
    return (
        0
        if len(failures) == 0 and not implicit_fail and not mid_crud_fail and not heatmap_cov_fail
        else 1
    )


if __name__ == "__main__":
    sys.exit(main())
