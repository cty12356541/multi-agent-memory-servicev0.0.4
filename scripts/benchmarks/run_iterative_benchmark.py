#!/usr/bin/env python3
"""
Iterative benchmark executor for reinforcement learning loop.
Skips corpus ingestion, runs only CRUD + recall tests.
Generates detailed JSON reports for optimization analysis.

Usage:
  python scripts/benchmarks/run_iterative_benchmark.py --base-url http://127.0.0.1:8000 --skip-ingest
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List

import importlib.util

_SCRIPT_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _SCRIPT_DIR.parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

# Import mega benchmark as a module to reuse its functions
_spec_mega = importlib.util.spec_from_file_location(
    "mega_bm",
    _SCRIPT_DIR / "run_mega_crud_benchmark.py",
)
_mega = importlib.util.module_from_spec(_spec_mega)
assert _spec_mega.loader
_spec_mega.loader.exec_module(_mega)


def _build_action_phrase_pool(size: int = 20) -> List[str]:
    """Build a pool of NL action phrases for testing."""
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


def run_test_phase_only(
    *,
    base_url: str,
    run_id: str,
    rsfx: str,
    data: Dict[str, Any],
    golden_cases: List[Dict[str, Any]],
    agent: str,
    tk_rw: str,
    tk_read: str,
    phrases: List[str],
    per_op_repeats: int,
    stream: bool,
    timeout: float,
) -> Dict[str, Any]:
    """Run only the test phase (CRUD + recall) without corpus ingestion."""
    
    op_lat: Dict[str, List[int]] = {"create": [], "read": [], "update": [], "delete": []}
    op_ok: Dict[str, int] = {"create": 0, "read": 0, "update": 0, "delete": 0}
    trace_samples: List[Dict[str, int]] = []
    failures: List[Dict[str, Any]] = []
    
    # Use existing workspaces from corpus ingestion
    corpus_ws = f"ultra-corpus-ws-{run_id}"
    corpus_sess = f"ultra-corpus-sess-{run_id}"
    
    roots = ["Lyra", "Aquila", "Orion", "Nova", "Helios", "Phoenix"]
    
    for gc in golden_cases:
        tier = str(gc["tier"])
        case_id = str(gc["case_id"])
        th = _mega._tier_hint(tier)
        
        for slot in range(per_op_repeats):
            phrase = phrases[slot % len(phrases)]
            root = roots[slot % len(roots)]
            old_code = f"IT-{tier[:1].upper()}-{rsfx}-{slot:04d}-O"
            new_code = f"IT-{tier[:1].upper()}-{rsfx}-{slot:04d}-N"
            entity = f"{root}-svc-{slot:04d}"
            distractor_a = f"{root}-DECOY-A-{slot:04d}"
            distractor_b = f"{root}-DECOY-B-{slot:04d}"
            ws = f"iterative-{tier}-ws-{run_id}-{slot:04d}"
            sess = f"iterative-{tier}-sess-{run_id}-{slot:04d}"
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
                print(f"[ITERATIVE][{tier}][{op}] {slot + 1}/{per_op_repeats}", file=sys.stderr, flush=True)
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
                    base_url,
                    body,
                    timeout,
                    stream=stream,
                    label=f"[{tier}/{op}/{slot}] ",
                )
                op_lat[op].append(out["elapsed_ms"])
                trace_samples.append(out.get("timing_ms") or {})
                if out.get("status") == 200:
                    op_ok[op] += 1
                else:
                    failures.append(
                        {
                            "tier": tier,
                            "slot": slot,
                            "op": op,
                            "status": out.get("status"),
                            "error": out.get("error"),
                        }
                    )
                return out
            
            one("create", create_req, tk_rw, True)
            one("read", read_req, tk_read, False)
            one("update", update_req, tk_rw, True)
            one("delete", delete_req, tk_rw, True)
    
    # Run recall tests for balanced ingests
    recall_results = []
    balanced_list = list(data.get("balanced_long_term_ingests") or [])
    if balanced_list:
        for item in balanced_list:
            cid = str(item.get("case_id") or "")
            shape = str(item.get("shape") or "unknown")
            questions = list(item.get("recall_questions") or [])
            
            for q_idx, q_item in enumerate(questions):
                question = str(q_item.get("question") or "")\
                    .replace("{run_id}", run_id)\
                    .replace("{run_suffix}", rsfx)
                expected_terms = list(q_item.get("expected_terms") or [])
                forbidden_terms = list(q_item.get("forbidden_terms") or [])
                
                print(f"[ITERATIVE][RECALL] {cid}/{q_idx+1}/{len(questions)}", file=sys.stderr, flush=True)
                
                body = {
                    "agent_name": agent,
                    "token_key": tk_read,
                    "request": question,
                    "workspace_id": corpus_ws,
                    "session_id": corpus_sess,
                    "task_id": f"recall-{cid}-q{q_idx}",
                    "write_back": False,
                    "dry_run": False,
                }
                
                out = _mega._post(base_url, body, timeout, stream=stream, label=f"[recall/{cid}/{q_idx}] ")
                
                # Check recall results
                text_blob = _mega._text_blob(out.get("response_json", {}))
                found = [term for term in expected_terms if term in text_blob]
                forbidden_found = [term for term in forbidden_terms if term in text_blob]
                
                passed = len(found) >= len(expected_terms) * 0.5 and len(forbidden_found) == 0
                
                recall_results.append({
                    "case_id": cid,
                    "shape": shape,
                    "question": question,
                    "expected_terms": expected_terms,
                    "found_terms": found,
                    "forbidden_terms": forbidden_terms,
                    "forbidden_found": forbidden_found,
                    "passed": passed,
                    "status": out.get("status"),
                    "elapsed_ms": out.get("elapsed_ms", 0),
                    "response_preview": text_blob[:200] if text_blob else "",
                })
    
    total_ops = per_op_repeats * len(golden_cases) * 4
    ok_ops = sum(op_ok.values())
    
    return {
        "total_crud_ops": total_ops,
        "http_200_ops": ok_ops,
        "op_ok_counts": dict(op_ok),
        "latency_ms_by_op": {k: _mega._stats(v) for k, v in op_lat.items()},
        "latency_trace_ms_aggregated": _mega._merge_timing_stats(trace_samples),
        "failures_sample": failures[:50],
        "failure_count": len(failures),
        "recall_results": recall_results,
        "recall_total": len(recall_results),
        "recall_passed": sum(1 for r in recall_results if r["passed"]),
    }


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Iterative benchmark executor for reinforcement learning loop"
    )
    ap.add_argument("--base-url", default=os.environ.get("E2E_BASE_URL", "http://127.0.0.1:8000").rstrip("/"))
    ap.add_argument(
        "--dataset",
        default=str(_REPO_ROOT / "tests" / "e2e" / "data" / "mega_crud_dataset.json"),
    )
    ap.add_argument("--per-op-repeats", type=int, default=10, help="Each of create/read/update/delete per tier (smaller for iterative mode)")
    ap.add_argument("--phrase-pool-size", type=int, default=20, help="NL modifier pool size")
    ap.add_argument("--tiers", default="long", help="Comma tiers: short,mid,long")
    ap.add_argument("--timeout", type=float, default=120.0)
    ap.add_argument("--no-stream", action="store_true", help="Disable SSE")
    ap.add_argument("--report-json", default="reports/iterative_benchmark_latest.json")
    args = ap.parse_args()
    
    stream = not args.no_stream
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
    
    run_id = f"iter-{int(time.time())}-{uuid.uuid4().hex[:8]}"
    rsfx = _mega._run_suffix(run_id)
    
    print(
        f"\n[ITERATIVE] run_id={run_id} per_op={n} tiers={tier_filter} stream={stream}\n",
        file=sys.stderr,
        flush=True,
    )
    
    # Run test phase only (skip ingestion)
    test_results = run_test_phase_only(
        base_url=args.base_url,
        run_id=run_id,
        rsfx=rsfx,
        data=data,
        golden_cases=tiers_use,
        agent=agent,
        tk_rw=tk_rw,
        tk_read=tk_read,
        phrases=phrases,
        per_op_repeats=n,
        stream=stream,
        timeout=args.timeout,
    )
    
    summary = {
        "run_id": run_id,
        "base_url": args.base_url,
        "per_op_repeats": n,
        "tiers": list(tier_filter),
        "golden_case_ids": [str(c.get("case_id")) for c in tiers_use],
        "streaming": stream,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        **test_results,
    }
    
    # Save reports
    rp = Path(args.report_json)
    rp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    
    ts = time.strftime("%Y%m%d_%H%M%S")
    stamped = rp.parent / f"iterative_benchmark_{ts}.json"
    stamped.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
