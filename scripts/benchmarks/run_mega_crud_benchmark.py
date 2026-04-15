#!/usr/bin/env python3
"""
Mega CRUD benchmark: sharded corpus (> est. context), tiered CRUD, recall battery, MD+JSON reports.

Run from repo root:
  python scripts/benchmarks/run_mega_crud_benchmark.py --base-url http://127.0.0.1:8000
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import statistics
import sys
import time
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List

import requests

from bench_db_evidence import three_store_evidence
from bench_memory_sse import post_memory_extended_stream

_SCRIPT_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _SCRIPT_DIR.parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))


def _run_suffix(run_id: str) -> str:
    parts = run_id.replace("_", "-").split("-")
    tail = parts[-1] if parts else run_id
    return (tail[:12] if tail else run_id[:12])


def _tier_hint(tier: str) -> str:
    if tier == "short":
        return "仅用于当前会话短期记忆，优先短期上下文。"
    if tier == "mid":
        return "请写入中期日志并保证后续会话可检索。"
    return "请写入长期知识，并尽量落到关系/图谱/向量层。"


def _stats(vals: List[int]) -> Dict[str, float]:
    if not vals:
        return {"count": 0, "avg_ms": 0.0, "p50_ms": 0.0, "p95_ms": 0.0, "max_ms": 0.0}
    s = sorted(vals)
    p50 = s[len(s) // 2]
    p95 = s[min(len(s) - 1, int(len(s) * 0.95))]
    return {
        "count": len(vals),
        "avg_ms": round(statistics.mean(vals), 2),
        "p50_ms": float(p50),
        "p95_ms": float(p95),
        "max_ms": float(max(s)),
    }


def _text_blob(resp_json: Dict[str, Any]) -> str:
    parts: List[str] = []
    ans = resp_json.get("answer")
    if isinstance(ans, str):
        parts.append(ans)
    for b in resp_json.get("memory_blocks") or []:
        if isinstance(b, dict):
            parts.append(str(b.get("title") or ""))
            parts.append(str(b.get("content") or ""))
            parts.append(str(b.get("reason") or ""))
    return "\n".join(parts)


def _text_repetition_rate(text: str) -> float:
    """
    Repetition risk proxy in [0, 1].
    Uses repeated 3-gram ratio over all 3-grams.
    """
    t = (text or "").strip()
    if len(t) < 12:
        return 0.0
    n = 3
    grams = [t[i : i + n] for i in range(len(t) - n + 1)]
    total = len(grams)
    if total <= 0:
        return 0.0
    uniq = len(set(grams))
    rep = 1.0 - (uniq / total)
    return max(0.0, min(1.0, float(rep)))


def _lexical_diversity(text: str) -> float:
    t = re.sub(r"\s+", "", text or "")
    if not t:
        return 0.0
    return float(len(set(t)) / len(t))


def _extract_llm_usage(payload: Dict[str, Any]) -> Dict[str, int]:
    """
    Best-effort usage extraction from known schema variants.
    """
    if not isinstance(payload, dict):
        return {"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

    ed = payload.get("execution_details") if isinstance(payload.get("execution_details"), dict) else {}
    trace = payload.get("trace") if isinstance(payload.get("trace"), dict) else {}

    llm_calls = 0
    for k in ("llm_calls", "llm_call_count", "model_calls", "estimated_llm_calls"):
        v = ed.get(k, 0)
        if isinstance(v, (int, float)):
            llm_calls = max(llm_calls, int(v))
    if llm_calls == 0 and isinstance(trace.get("llm_route"), str):
        # If route exists and we got a normal response, use a conservative estimate.
        llm_calls = 1

    prompt_tokens = 0
    completion_tokens = 0
    total_tokens = 0

    usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
    prompt_tokens = int(usage.get("prompt_tokens") or usage.get("input_tokens") or 0)
    completion_tokens = int(usage.get("completion_tokens") or usage.get("output_tokens") or 0)
    total_tokens = int(usage.get("total_tokens") or (prompt_tokens + completion_tokens))

    if total_tokens == 0 and isinstance(ed.get("token_usage"), dict):
        tu = ed.get("token_usage") or {}
        prompt_tokens = int(tu.get("prompt_tokens") or prompt_tokens or 0)
        completion_tokens = int(tu.get("completion_tokens") or completion_tokens or 0)
        total_tokens = int(tu.get("total_tokens") or (prompt_tokens + completion_tokens))

    return {
        "llm_calls": int(llm_calls),
        "prompt_tokens": int(prompt_tokens),
        "completion_tokens": int(completion_tokens),
        "total_tokens": int(total_tokens),
    }


def _old_code_safely_deprecated(blob: str, old_code: str) -> bool:
    if old_code not in blob:
        return True
    window = 40
    idx = blob.find(old_code)
    start = max(0, idx - window)
    end = min(len(blob), idx + len(old_code) + window)
    near = blob[start:end]
    return bool(re.search(r"(作废|失效|废弃|obsolete|invalid)", near, re.IGNORECASE))


def _post(
    base_url: str,
    body: Dict[str, Any],
    timeout: float,
    *,
    stream: bool = False,
    label: str = "",
) -> Dict[str, Any]:
    if stream:
        return post_memory_extended_stream(
            base_url, body, timeout, stream_to=sys.stderr, label=label
        )
    t0 = time.perf_counter()
    try:
        r = requests.post(f"{base_url}/api/v1/memory/extended", json=body, timeout=timeout)
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        try:
            payload = r.json()
        except Exception:
            payload = {"raw": r.text[:1000]}
        trace = payload.get("trace") if isinstance(payload, dict) else {}
        timing_ms = trace.get("timing_ms") if isinstance(trace, dict) else {}
        if not isinstance(timing_ms, dict):
            timing_ms = {}
        return {
            "status": r.status_code,
            "json": payload if isinstance(payload, dict) else {},
            "elapsed_ms": elapsed_ms,
            "error": None,
            "timing_ms": {k: int(v) for k, v in timing_ms.items() if isinstance(v, (int, float))},
            "llm_usage": _extract_llm_usage(payload if isinstance(payload, dict) else {}),
            "output_chars": len(_text_blob(payload if isinstance(payload, dict) else {})),
            "output_repetition_rate": _text_repetition_rate(_text_blob(payload if isinstance(payload, dict) else {})),
            "output_lexical_diversity": _lexical_diversity(_text_blob(payload if isinstance(payload, dict) else {})),
        }
    except Exception as e:
        return {
            "status": 0,
            "json": {},
            "elapsed_ms": int((time.perf_counter() - t0) * 1000),
            "error": str(e),
            "timing_ms": {},
            "llm_usage": {"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            "output_chars": 0,
            "output_repetition_rate": 0.0,
            "output_lexical_diversity": 0.0,
        }


def _preflight(base_url: str, timeout: float) -> Dict[str, Any]:
    ok = True
    checks: List[Dict[str, Any]] = []
    for path in ("/", "/api/v1/health"):
        try:
            rr = requests.get(f"{base_url}{path}", timeout=timeout)
            body = rr.json() if rr.headers.get("content-type", "").startswith("application/json") else {}
            checks.append({"path": path, "status": rr.status_code, "body": body})
            if path == "/api/v1/health" and (
                rr.status_code != 200
                or not isinstance(body, dict)
                or body.get("status") != "healthy"
            ):
                ok = False
        except Exception as e:
            checks.append({"path": path, "status": 0, "error": str(e)})
            ok = False
    return {"ok": ok, "checks": checks}


def _pad_ingest_to_min_chars(
    base: str,
    min_chars: int,
    run_id: str,
    seq: int,
    noise_cfg: Dict[str, Any],
) -> str:
    if len(base) >= min_chars:
        return base
    lt = str(noise_cfg.get("line_template") or "")
    if not lt:
        return base * ((min_chars // max(len(base), 1)) + 1)
    out = base + f"\n[BAL-PAD|{run_id}|seq={seq}]\n"
    i = 0
    while len(out) < min_chars and i < 400000:
        out += lt.format(
            run_id=run_id,
            shard_idx=seq * 100000 + (i % 99999),
            line_no=i,
            lat=i % 200,
            digest=hashlib.sha256(f"{run_id}:balpad:{seq}:{i}".encode()).hexdigest()[:20],
            wrong_budget=300000 + (i % 9999),
            alias=i % 1000,
        )
        i += 1
    return out


def _resolve_effective_target_chars(
    args: argparse.Namespace,
    meta: Dict[str, Any],
    cpt: float,
) -> tuple[int, int]:
    """Returns (effective_target_chars, resolved_target_tokens_for_report)."""
    meta_tok = int(meta.get("default_target_tokens") or 30000)
    resolved_tokens = args.target_tokens or meta_tok
    if getattr(args, "target_chars", 0) and int(args.target_chars) > 0:
        return int(args.target_chars), resolved_tokens
    if args.target_tokens and int(args.target_tokens) > 0:
        return int(int(args.target_tokens) * cpt), int(args.target_tokens)
    mc = int(meta.get("default_target_chars") or 0)
    if mc > 0:
        return mc, resolved_tokens
    return int(resolved_tokens * cpt), resolved_tokens


def _build_noise_shard(
    run_id: str,
    shard_idx: int,
    noise_cfg: Dict[str, Any],
    target_chars: int,
) -> str:
    preamble = noise_cfg["preamble"].format(run_id=run_id, shard_idx=shard_idx)
    lt = noise_cfg["line_template"]
    lines: List[str] = []
    line_no = 0
    buf = preamble
    while len(buf) < target_chars:
        lat = (line_no * 13 + shard_idx * 7) % 200
        digest = hashlib.sha256(f"{run_id}:{shard_idx}:{line_no}".encode()).hexdigest()[:24]
        wrong_budget = 100000 + (line_no % 999)
        alias = line_no % 1000
        lines.append(
            lt.format(
                run_id=run_id,
                shard_idx=shard_idx,
                line_no=line_no,
                lat=lat,
                digest=digest,
                wrong_budget=wrong_budget,
                alias=alias,
            )
        )
        buf = preamble + "".join(lines)
        line_no += 1
        if line_no > 500000:
            break
    return buf


def _merge_timing_stats(samples: List[Dict[str, int]]) -> Dict[str, Dict[str, float]]:
    keys: set[str] = set()
    for s in samples:
        keys.update(s.keys())
    out: Dict[str, Dict[str, float]] = {}
    for k in sorted(keys):
        vals = [int(s[k]) for s in samples if k in s]
        out[k] = _stats(vals)
    return out


def _format_case_templates(
    tmpl: str,
    *,
    run_id: str,
    case_id: str,
    entity: str,
    old_code: str,
    new_code: str,
    tier_hint: str,
    needle_fact: str,
    distractor_a: str,
    distractor_b: str,
) -> str:
    return (
        tmpl.replace("{run_id}", run_id)
        .replace("{case_id}", case_id)
        .replace("{entity}", entity)
        .replace("{old_code}", old_code)
        .replace("{new_code}", new_code)
        .replace("{tier_hint}", tier_hint)
        .replace("{needle_fact}", needle_fact)
        .replace("{distractor_a}", distractor_a)
        .replace("{distractor_b}", distractor_b)
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="Mega CRUD benchmark (sharded corpus + tiered CRUD + recall)")
    ap.add_argument("--base-url", default=os.environ.get("E2E_BASE_URL", "http://127.0.0.1:8000").rstrip("/"))
    ap.add_argument(
        "--dataset",
        default=str(_REPO_ROOT / "tests" / "e2e" / "data" / "mega_crud_dataset.json"),
    )
    ap.add_argument("--target-tokens", type=int, default=0, help="0 = use dataset meta default (ignored if --target-chars set)")
    ap.add_argument(
        "--target-chars",
        type=int,
        default=0,
        help="Minimum total ingest characters (noise+balanced); 0 = use meta default_target_chars or derive from tokens.",
    )
    ap.add_argument(
        "--skip-balanced",
        action="store_true",
        help="Skip balanced_long_term_ingests (A/B/C) and their recall battery.",
    )
    ap.add_argument("--timeout", type=float, default=120.0)
    ap.add_argument("--retries", type=int, default=1)
    ap.add_argument("--sleep-after-ingest", type=float, default=0.0)
    ap.add_argument("--tiers", default="short,mid,long", help="Comma subset of short,mid,long")
    ap.add_argument("--skip-noise", action="store_true")
    ap.add_argument("--skip-twin", action="store_true")
    ap.add_argument("--report-json", default="reports/mega_crud_benchmark_latest.json")
    ap.add_argument("--report-md", default="reports/mega_crud_benchmark_latest.md")
    ap.add_argument("--strict-gate", action="store_true", help="Exit 1 unless thresholds met")
    ap.add_argument("--crud-pass-rate", type=float, default=0.66)
    ap.add_argument("--recall-pass-rate", type=float, default=0.5)
    ap.add_argument(
        "--require-neo4j",
        action="store_true",
        help="Include Neo4j ok in success gate (default: Postgres+Qdrant only).",
    )
    ap.add_argument(
        "--stream",
        action="store_true",
        help="Use POST /memory/extended/stream (true SSE); print phases/answer/llm_chunk to stderr. Prefer: python -u ...",
    )
    args = ap.parse_args()

    dataset_path = Path(args.dataset)
    data = json.loads(dataset_path.read_text(encoding="utf-8"))
    meta = data.get("meta") or {}
    noise_cfg = data.get("noise_ingest") or {}
    twin_cfg = data.get("twin_corpus") or {}
    golden_cases: List[Dict[str, Any]] = list(data.get("golden_cases") or [])
    recall_battery: List[Dict[str, Any]] = list(data.get("recall_battery") or [])
    balanced_list: List[Dict[str, Any]] = [] if args.skip_balanced else list(data.get("balanced_long_term_ingests") or [])

    tier_filter = {t.strip() for t in args.tiers.split(",") if t.strip()}
    golden_cases = [c for c in golden_cases if c.get("tier") in tier_filter]
    if not golden_cases:
        print("No golden cases after tier filter.", file=sys.stderr)
        return 2

    cpt = float(meta.get("chars_per_token_estimate") or 2.5)
    effective_target_chars, target_tokens = _resolve_effective_target_chars(args, meta, cpt)
    shard_chars = int(meta.get("noise_shard_target_chars") or 8000)
    shards_max = int(meta.get("noise_shards_max") or 200)
    twin_shards = int(meta.get("twin_noise_shards") or 4)
    agent = str(meta.get("agent_name") or "mega-benchmark-agent")
    tk_rw = str(meta.get("token_rw") or "tk_rw")
    tk_read = str(meta.get("token_read") or "tk_read")

    run_id = f"mega-{int(time.time())}-{uuid.uuid4().hex[:8]}"
    twin_run_id = f"mega-twin-{int(time.time())}-{uuid.uuid4().hex[:8]}"
    rsfx = _run_suffix(run_id)

    pre = _preflight(args.base_url, min(args.timeout, 20.0))
    if not pre.get("ok"):
        print(json.dumps({"success": False, "reason": "preflight", "preflight": pre}, indent=2))
        return 1

    corpus_ws = f"mega-corpus-ws-{run_id}"
    corpus_sess = f"mega-corpus-sess-{run_id}"

    noise_records: List[Dict[str, Any]] = []
    balanced_ingest_records: List[Dict[str, Any]] = []
    total_chars = 0
    est_tokens = 0.0
    shard_idx = 0
    noise_between = max(1, int(meta.get("noise_shards_between_balanced", 3)))
    bal_cycle = 0
    noise_since_balanced = 0

    def _ingest_balanced_once(item: Dict[str, Any], seq: int, tag: str) -> None:
        nonlocal total_chars
        cid = str(item.get("case_id") or f"bal-{seq}")
        shape = str(item.get("shape") or "unknown")
        min_c = int(item.get("min_chars_for_ingest") or 0)
        tmpl = str(item.get("ingest_template") or "")
        core = (
            tmpl.replace("{run_id}", run_id)
            .replace("{run_suffix}", rsfx)
            .replace("{seq}", str(seq))
        )
        text = _pad_ingest_to_min_chars(core, min_c, run_id, seq, noise_cfg)
        body = {
            "agent_name": agent,
            "token_key": tk_rw,
            "request": text,
            "workspace_id": corpus_ws,
            "session_id": corpus_sess,
            "task_id": f"bal-{cid}-{seq}",
            "write_back": True,
            "dry_run": False,
        }
        last = _post(
            args.base_url,
            body,
            args.timeout,
            stream=args.stream,
            label=f"[{tag}/{cid}] ",
        )
        for _ in range(max(0, int(args.retries))):
            if last["status"] == 200:
                break
            time.sleep(0.5)
            last = _post(
                args.base_url,
                body,
                args.timeout,
                stream=args.stream,
                label=f"[{tag}/{cid}] ",
            )
        balanced_ingest_records.append(
            {
                "case_id": cid,
                "shape": shape,
                "seq": seq,
                "chars": len(text),
                "status": last["status"],
                "elapsed_ms": last["elapsed_ms"],
                "error": last.get("error"),
                "tag": tag,
            }
        )
        total_chars += len(text)

    if not args.skip_noise:
        while total_chars < effective_target_chars and shard_idx < shards_max:
            if balanced_list and noise_since_balanced >= noise_between:
                item = balanced_list[bal_cycle % len(balanced_list)]
                _ingest_balanced_once(item, bal_cycle, "balanced")
                bal_cycle += 1
                noise_since_balanced = 0
                if total_chars >= effective_target_chars:
                    break
            text = _build_noise_shard(run_id, shard_idx, noise_cfg, shard_chars)
            body = {
                "agent_name": agent,
                "token_key": tk_rw,
                "request": text,
                "workspace_id": corpus_ws,
                "session_id": corpus_sess,
                "task_id": f"noise-{shard_idx}",
                "write_back": True,
                "dry_run": False,
            }
            last = _post(
                args.base_url,
                body,
                args.timeout,
                stream=args.stream,
                label=f"[noise#{shard_idx}] ",
            )
            for _ in range(max(0, int(args.retries))):
                if last["status"] == 200:
                    break
                time.sleep(0.5)
                last = _post(
                    args.base_url,
                    body,
                    args.timeout,
                    stream=args.stream,
                    label=f"[noise#{shard_idx}] ",
                )
            noise_records.append(
                {
                    "shard": shard_idx,
                    "chars": len(text),
                    "status": last["status"],
                    "elapsed_ms": last["elapsed_ms"],
                    "error": last.get("error"),
                }
            )
            total_chars += len(text)
            est_tokens = total_chars / cpt
            shard_idx += 1
            noise_since_balanced += 1

    if balanced_list:
        seen_balanced = {r["case_id"] for r in balanced_ingest_records}
        catch_seq = bal_cycle
        for item in balanced_list:
            cid = str(item.get("case_id") or "")
            if cid and cid not in seen_balanced:
                _ingest_balanced_once(item, catch_seq, "balanced-catchup")
                catch_seq += 1
                bal_cycle += 1
                seen_balanced.add(cid)

    twin_records: List[Dict[str, Any]] = []
    if not args.skip_twin and twin_cfg:
        twin_ws = f"mega-corpus-ws-{twin_run_id}"
        twin_sess = f"mega-corpus-sess-{twin_run_id}"
        preamble_t = twin_cfg.get("preamble", "").format(twin_run_id=twin_run_id)
        lt_t = twin_cfg.get("line_template", "")
        for ts in range(twin_shards):
            lines: List[str] = [preamble_t]
            for line_no in range(400):
                lines.append(
                    lt_t.format(twin_run_id=twin_run_id, shard_idx=ts, line_no=line_no)
                )
            ttext = "".join(lines)
            body = {
                "agent_name": agent,
                "token_key": tk_rw,
                "request": ttext[:shard_chars],
                "workspace_id": twin_ws,
                "session_id": twin_sess,
                "task_id": f"twin-noise-{ts}",
                "write_back": True,
                "dry_run": False,
            }
            tr = _post(
                args.base_url,
                body,
                args.timeout,
                stream=args.stream,
                label=f"[twin#{ts}] ",
            )
            twin_records.append({"shard": ts, "status": tr["status"], "elapsed_ms": tr["elapsed_ms"]})

    if args.sleep_after_ingest > 0:
        time.sleep(args.sleep_after_ingest)

    est_tokens = total_chars / cpt if cpt > 0 else 0.0
    balanced_recall_results: List[Dict[str, Any]] = []
    for item in balanced_list:
        shape = str(item.get("shape") or "unknown")
        cid = str(item.get("case_id") or "")
        for qi, rq in enumerate(item.get("recall_questions") or []):
            qraw = str(rq.get("question") or "")
            question = qraw.format(run_id=run_id, run_suffix=rsfx)
            expected_raw = rq.get("expected_terms") or []
            expected = [str(t).format(run_id=run_id, run_suffix=rsfx) for t in expected_raw]
            min_hits = int(rq.get("min_hits", 0) or 0)
            if expected:
                min_hits = max(min_hits, (len(expected) + 1) // 2)
            body = {
                "agent_name": agent,
                "token_key": tk_read,
                "request": question,
                "workspace_id": corpus_ws,
                "session_id": corpus_sess,
                "task_id": f"bal-recall-{cid}-{qi}",
                "write_back": False,
                "dry_run": False,
            }
            rr = _post(
                args.base_url,
                body,
                args.timeout,
                stream=args.stream,
                label=f"[bal-recall/{cid}/{qi}] ",
            )
            blob = _text_blob(rr["json"])
            misses = [t for t in expected if t not in blob]
            matched = len(expected) - len(misses)
            ok = rr["status"] == 200 and (not expected or matched >= min_hits)
            balanced_recall_results.append(
                {
                    "case_id": cid,
                    "shape": shape,
                    "question": question,
                    "expected_terms": expected,
                    "missing_terms": misses,
                    "matched_terms": matched,
                    "min_hits_required": min_hits,
                    "ok": ok,
                    "status": rr["status"],
                    "answer_excerpt": blob[:500],
                }
            )

    by_shape = defaultdict(lambda: {"ok": 0, "total": 0})
    for br in balanced_recall_results:
        sh = br.get("shape") or "unknown"
        by_shape[sh]["total"] += 1
        if br.get("ok"):
            by_shape[sh]["ok"] += 1
    balanced_recall_ok = sum(1 for x in balanced_recall_results if x.get("ok"))
    balanced_recall_total = len(balanced_recall_results)
    balanced_recall_rate = 0.0 if balanced_recall_total == 0 else balanced_recall_ok / balanced_recall_total

    ingest_by_shape: Dict[str, int] = {}
    for r in balanced_ingest_records:
        sh = str(r.get("shape") or "unknown")
        ingest_by_shape[sh] = ingest_by_shape.get(sh, 0) + 1

    case_ctx: Dict[str, Dict[str, Any]] = {}
    crud_results: List[Dict[str, Any]] = []
    client_lat: Dict[str, List[int]] = {"create": [], "read": [], "update": [], "delete": [], "verify": []}
    trace_samples: List[Dict[str, int]] = []

    for gc in golden_cases:
        case_id = str(gc["case_id"])
        tier = str(gc["tier"])
        entity = str(gc["entity"])
        old_code = f"MGA-ALPHA-{rsfx}-{case_id}"
        new_code = f"MGA-PRIME-{rsfx}-{case_id}-REV2"
        needle_template = str(gc.get("needle_fact") or "")
        needle_fact = needle_template.format(run_id=run_id, run_suffix=rsfx) if needle_template else ""
        distractor_a = str(gc.get("distractor_a") or "DECOY-A")
        distractor_b = str(gc.get("distractor_b") or "DECOY-B")
        th = _tier_hint(tier)
        ws = f"mega-{tier}-ws-{run_id}-{case_id}"
        sess = f"mega-{tier}-sess-{run_id}-{case_id}"

        fmt = lambda t: _format_case_templates(
            t,
            run_id=run_id,
            case_id=case_id,
            entity=entity,
            old_code=old_code,
            new_code=new_code,
            tier_hint=th,
            needle_fact=needle_fact,
            distractor_a=distractor_a,
            distractor_b=distractor_b,
        )

        create_req = fmt(str(gc["create_template"]))
        read_req = fmt(str(gc["read_template"]))
        update_req = fmt(str(gc["update_template"]))
        delete_req = fmt(str(gc["delete_template"]))
        verify_req = fmt(str(gc["verify_template"]))

        def do_nl(req: str, token: str, wb: bool, op: str) -> Dict[str, Any]:
            body = {
                "agent_name": agent,
                "token_key": token,
                "request": req,
                "workspace_id": ws,
                "session_id": sess,
                "task_id": case_id,
                "write_back": wb,
                "dry_run": False,
            }
            out = _post(
                args.base_url,
                body,
                args.timeout,
                stream=args.stream,
                label=f"[{case_id}/{op}] ",
            )
            client_lat[op].append(out["elapsed_ms"])
            trace_samples.append(out.get("timing_ms") or {})
            return out

        create = do_nl(create_req, tk_rw, True, "create")
        read = do_nl(read_req, tk_read, False, "read")
        update = do_nl(update_req, tk_rw, True, "update")
        delete_nl = do_nl(delete_req, tk_rw, True, "delete")
        verify = do_nl(verify_req, tk_read, False, "verify")

        b1 = _text_blob(read["json"])
        b2 = _text_blob(verify["json"])
        ok_read = old_code in b1
        ok_verify = (new_code in b2) and _old_code_safely_deprecated(b2, old_code)
        final_ok = (
            create["status"] == 200
            and read["status"] == 200
            and update["status"] == 200
            and delete_nl["status"] == 200
            and verify["status"] == 200
            and ok_read
            and ok_verify
        )

        case_ctx[case_id] = {
            "run_id": run_id,
            "tier": tier,
            "workspace_id": ws,
            "session_id": sess,
            "old_code": old_code,
            "new_code": new_code,
            "needle_fact": needle_fact,
            "distractor_a": distractor_a,
            "distractor_b": distractor_b,
            "entity": entity,
        }

        crud_results.append(
            {
                "case_id": case_id,
                "tier": tier,
                "final_ok": final_ok,
                "ok_read": ok_read,
                "ok_verify": ok_verify,
                "status_chain": [
                    create["status"],
                    read["status"],
                    update["status"],
                    delete_nl["status"],
                    verify["status"],
                ],
                "verify_answer_excerpt": b2[:800],
            }
        )

    recall_results: List[Dict[str, Any]] = []
    for rq in recall_battery:
        cid = str(rq.get("case_id") or "")
        if cid not in case_ctx:
            continue
        ctx = case_ctx[cid]
        qraw = str(rq["question"])
        question = (
            qraw.replace("{run_id}", run_id)
            .replace("{run_suffix}", rsfx)
            .replace("{new_code}", ctx["new_code"])
            .replace("{old_code}", ctx["old_code"])
            .replace("{distractor_a}", ctx["distractor_a"])
            .replace("{distractor_b}", ctx["distractor_b"])
        )
        expected = []
        for t in rq.get("expected_terms") or []:
            ts = str(t).format(
                run_id=run_id,
                run_suffix=rsfx,
                new_code=ctx["new_code"],
                old_code=ctx["old_code"],
            )
            expected.append(ts)
        forbidden: List[str] = []
        for t in rq.get("forbidden_terms") or []:
            forbidden.append(
                str(t).format(
                    run_id=run_id,
                    run_suffix=rsfx,
                    new_code=ctx["new_code"],
                    old_code=ctx["old_code"],
                    distractor_a=ctx["distractor_a"],
                    distractor_b=ctx["distractor_b"],
                )
            )
        body = {
            "agent_name": agent,
            "token_key": tk_read,
            "request": question,
            "workspace_id": ctx["workspace_id"],
            "session_id": ctx["session_id"],
            "task_id": f"recall-{cid}",
            "write_back": False,
            "dry_run": False,
        }
        rr = _post(
            args.base_url,
            body,
            args.timeout,
            stream=args.stream,
            label=f"[recall/{cid}] ",
        )
        blob = _text_blob(rr["json"])
        misses = [t for t in expected if t not in blob]
        bad = [t for t in forbidden if t in blob]
        strict = bool(rq.get("strict_forbidden"))
        ok = rr["status"] == 200 and not misses and (not strict or not bad)
        recall_results.append(
            {
                "case_id": cid,
                "question": question,
                "expected_terms": expected,
                "missing_terms": misses,
                "forbidden_terms": forbidden,
                "forbidden_hits": bad,
                "ok": ok,
                "status": rr["status"],
                "answer_excerpt": blob[:600],
            }
        )

    crud_ok = sum(1 for x in crud_results if x.get("final_ok"))
    crud_total = len(crud_results)
    crud_rate = 0.0 if crud_total == 0 else crud_ok / crud_total

    rec_ok = sum(1 for x in recall_results if x.get("ok"))
    rec_total = len(recall_results)
    rec_rate = 0.0 if rec_total == 0 else rec_ok / rec_total

    noise_http_ok = all(r["status"] == 200 for r in noise_records) if noise_records else True

    db_primary = three_store_evidence(run_id)
    db_twin = three_store_evidence(twin_run_id) if not args.skip_twin else {}

    def _db_gate(db: Dict[str, Any]) -> bool:
        pg = db.get("postgres") or {}
        qd = db.get("qdrant") or {}
        if not pg.get("ok") or not qd.get("ok"):
            return False
        if args.require_neo4j:
            return bool((db.get("neo4j") or {}).get("ok"))
        return True

    success = (
        noise_http_ok
        and crud_rate >= args.crud_pass_rate
        and rec_rate >= args.recall_pass_rate
        and _db_gate(db_primary)
    )

    target_chars_met = bool(total_chars >= effective_target_chars)

    summary: Dict[str, Any] = {
        "run_id": run_id,
        "twin_run_id": twin_run_id,
        "base_url": args.base_url,
        "target_tokens": target_tokens,
        "effective_target_chars": effective_target_chars,
        "ingest_total_chars": total_chars,
        "target_chars_met": target_chars_met,
        "chars_per_token_estimate": cpt,
        "noise_shards_written": len(noise_records),
        "noise_total_chars": total_chars,
        "noise_estimated_tokens": round(total_chars / cpt, 2) if total_chars else 0.0,
        "noise_http_all_ok": noise_http_ok,
        "balanced_ingest_records": balanced_ingest_records,
        "balanced_ingest_count_by_shape": ingest_by_shape,
        "balanced_recall_results": balanced_recall_results,
        "balanced_recall_ok": balanced_recall_ok,
        "balanced_recall_total": balanced_recall_total,
        "balanced_recall_rate": round(balanced_recall_rate, 4),
        "balanced_recall_by_shape": dict(by_shape),
        "twin_ingest_records": twin_records,
        "crud_pass_rate_threshold": args.crud_pass_rate,
        "recall_pass_rate_threshold": args.recall_pass_rate,
        "crud_ok": crud_ok,
        "crud_total": crud_total,
        "crud_rate": round(crud_rate, 4),
        "recall_ok": rec_ok,
        "recall_total": rec_total,
        "recall_rate": round(rec_rate, 4),
        "latency_client_ms_by_op": {k: _stats(v) for k, v in client_lat.items()},
        "latency_trace_ms_aggregated": _merge_timing_stats(trace_samples),
        "db_checks_primary": db_primary,
        "db_checks_twin": db_twin,
        "require_neo4j_gate": bool(args.require_neo4j),
        "sse_streaming": bool(args.stream),
        "preflight": pre,
        "noise_shard_sample_errors": [r for r in noise_records if r.get("status") != 200][:10],
        "crud_results": crud_results,
        "recall_results": recall_results,
        "success": success,
    }

    ts_name = time.strftime("%Y%m%d_%H%M%S")
    report_json_path = Path(args.report_json)
    stamped = report_json_path.parent / f"mega_crud_benchmark_{ts_name}.json"
    for path in (report_json_path, stamped):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    md_lines = [
        "# Mega CRUD Memory Benchmark",
        "",
        "## Summary",
        f"- **run_id**: `{run_id}`",
        f"- **twin_run_id** (decoy corpus): `{twin_run_id}`",
        f"- **success** (gate): `{success}`",
        f"- **ingest total chars**: {total_chars} (target {effective_target_chars}, met={target_chars_met})",
        f"- **noise shards**: {len(noise_records)} (~{summary['noise_estimated_tokens']} est. tokens, cpt={cpt})",
        f"- **balanced A/B/C ingests**: {len(balanced_ingest_records)} by shape `{ingest_by_shape}`",
        f"- **balanced recall**: {balanced_recall_ok}/{balanced_recall_total} ({balanced_recall_rate:.2%}), by_shape `{dict(by_shape)}`",
        f"- **CRUD rounds OK**: {crud_ok}/{crud_total} ({crud_rate:.2%}, threshold {args.crud_pass_rate:.0%})",
        f"- **Recall battery OK**: {rec_ok}/{rec_total} ({rec_rate:.2%}, threshold {args.recall_pass_rate:.0%})",
        f"- **DB gate**: Postgres+Qdrant required; Neo4j {'required' if args.require_neo4j else 'informational only'}",
        f"- **SSE streaming client**: `{bool(args.stream)}` (phases/answer chunks on stderr when true; use `python -u` for unbuffered console)",
        "",
        "## Client latency by CRUD phase (ms)",
    ]
    for op, st in summary["latency_client_ms_by_op"].items():
        md_lines.append(
            f"- **{op}**: count={int(st['count'])} avg={st['avg_ms']} p50={st['p50_ms']} p95={st['p95_ms']} max={st['max_ms']}"
        )
    md_lines += ["", "## Server trace timing_ms (aggregated across CRUD requests)", ""]
    for stage, st in summary["latency_trace_ms_aggregated"].items():
        md_lines.append(
            f"- **{stage}**: count={int(st['count'])} avg={st['avg_ms']} p50={st['p50_ms']} p95={st['p95_ms']}"
        )
    md_lines += ["", "## Database evidence (primary run_id)", ""]
    for name, payload in db_primary.items():
        md_lines.append(f"- **{name}**: `{payload}`")
    if db_twin:
        md_lines += ["", "## Database evidence (twin run_id)", ""]
        for name, payload in db_twin.items():
            md_lines.append(f"- **{name}**: `{payload}`")
    md_lines += ["", "## CRUD detail", ""]
    for row in crud_results:
        md_lines.append(
            f"- `{row['case_id']}` ({row['tier']}): final_ok={row['final_ok']} ok_read={row['ok_read']} ok_verify={row['ok_verify']} chain={row['status_chain']}"
        )
    md_lines += ["", "## Recall battery", ""]
    for row in recall_results:
        md_lines.append(
            f"- `{row['case_id']}` ok={row['ok']} missing={row.get('missing_terms')} forbidden_hits={row.get('forbidden_hits')}"
        )
    md_lines += ["", "## 三库均衡 (balanced A_fact / B_relation / C_document)", ""]
    md_lines.append(f"- ingest counts by shape: `{ingest_by_shape}`")
    md_lines.append(f"- recall by shape: `{dict(by_shape)}` (keyword gate on corpus workspace)")
    for row in balanced_recall_results[:30]:
        md_lines.append(
            f"- `{row.get('shape')}` / `{row.get('case_id')}` ok={row.get('ok')} missing={row.get('missing_terms')}"
        )
    if len(balanced_recall_results) > 30:
        md_lines.append(f"- ... ({len(balanced_recall_results)} total, see JSON)")
    md_lines += [
        "",
        "## Appendix",
        f"- Full JSON: `{report_json_path.resolve()}` and `{stamped.resolve()}`",
        f"- Dataset: `{dataset_path.resolve()}`",
        f"- Command: `python scripts/benchmarks/run_mega_crud_benchmark.py --base-url {args.base_url}`",
        "",
    ]
    report_md = Path(args.report_md)
    report_md.parent.mkdir(parents=True, exist_ok=True)
    report_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    _print_keys = (
        "crud_results",
        "recall_results",
        "balanced_recall_results",
        "balanced_ingest_records",
    )
    print(json.dumps({k: summary[k] for k in summary if k not in _print_keys}, ensure_ascii=False, indent=2))

    if args.strict_gate:
        return 0 if success else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
