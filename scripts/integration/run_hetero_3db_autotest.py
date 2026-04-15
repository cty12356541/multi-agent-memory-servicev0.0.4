#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List

import requests

from bench_db_evidence import (
    default_neo4j_conf,
    default_postgres_conf,
    default_qdrant_conf,
    neo4j_evidence,
    postgres_evidence,
    qdrant_evidence,
)


def _load_cases(path: Path) -> List[Dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8"))


def _preflight(base_url: str, timeout: float) -> Dict[str, Any]:
    out: Dict[str, Any] = {"ok": False, "checks": []}
    for path in ("/", "/api/v1/health"):
        if path == "/":
            try:
                rr = requests.get(f"{base_url}{path}", timeout=timeout)
                body = rr.json() if rr.headers.get("content-type", "").startswith("application/json") else {}
                out["checks"].append({"path": path, "status": rr.status_code, "body": body})
            except Exception as e:
                out["checks"].append({"path": path, "status": 0, "error": str(e)})
        else:
            try:
                rr = requests.get(f"{base_url}{path}", timeout=timeout)
                body = rr.json() if rr.headers.get("content-type", "").startswith("application/json") else {}
                out["checks"].append({"path": path, "status": rr.status_code, "body": body})
            except Exception as e:
                out["checks"].append({"path": path, "status": 0, "error": str(e)})
    ok_root = any(c.get("path") == "/" and c.get("status") == 200 for c in out["checks"])
    ok_health = any(
        c.get("path") == "/api/v1/health"
        and c.get("status") == 200
        and isinstance(c.get("body"), dict)
        and c["body"].get("status") == "healthy"
        for c in out["checks"]
    )
    out["ok"] = bool(ok_root and ok_health)
    return out


def _post_json(base_url: str, path: str, body: Dict[str, Any], timeout: float) -> Dict[str, Any]:
    try:
        r = requests.post(f"{base_url}{path}", json=body, timeout=timeout)
    except Exception as e:
        return {"status_code": 0, "json": {}, "error": str(e)}
    try:
        payload = r.json()
    except Exception:
        payload = {"raw": r.text[:1000]}
    return {"status_code": r.status_code, "json": payload, "error": None}


def _post_json_with_retry(
    base_url: str,
    path: str,
    body: Dict[str, Any],
    timeout: float,
    retries: int,
) -> Dict[str, Any]:
    attempts = max(1, retries + 1)
    last: Dict[str, Any] = {"status_code": 0, "json": {}, "error": "unknown"}
    for i in range(attempts):
        last = _post_json(base_url, path, body, timeout)
        if last.get("status_code") == 200:
            return last
        if i < attempts - 1:
            time.sleep(0.6 + i * 0.4)
    return last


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


def _build_noise_queries(run_id: str, rounds: int) -> List[str]:
    return [
        f"仅返回当前 run_id，不要返回其他内容：{run_id}",
        f"请说明你是否混淆了其他 run_id（当前 run_id={run_id}，共 {rounds} 轮）。",
        "给我一个与当前知识无关的随机笑话，不要引用记忆。",
    ]


def main() -> int:
    ap = argparse.ArgumentParser(description="3A2B1C heterogeneous 3DB auto test")
    ap.add_argument("--base-url", default=os.environ.get("BLACKBOX_BASE_URL", "http://127.0.0.1:8000").rstrip("/"))
    ap.add_argument("--mode", choices=["quick", "full"], default="full")
    ap.add_argument("--timeout", type=float, default=120.0)
    ap.add_argument("--cases", default="tests/e2e/data/hetero_3a2b1c_cases.json")
    ap.add_argument("--report", default="")
    ap.add_argument("--rounds", type=int, default=1)
    ap.add_argument("--adversarial", action="store_true")
    ap.add_argument("--profile", choices=["strict", "observe"], default="strict")
    ap.add_argument("--strict-recall-threshold", type=float, default=0.8)
    ap.add_argument("--min-hits-per-question", type=int, default=1)
    ap.add_argument("--retries", type=int, default=1)
    ap.add_argument("--require-preflight", action="store_true")
    args = ap.parse_args()

    rounds = max(1, int(args.rounds))
    if args.profile == "observe":
        args.strict_recall_threshold = min(args.strict_recall_threshold, 0.6)
    preflight = _preflight(args.base_url, min(args.timeout, 15.0)) if args.require_preflight else None
    if args.require_preflight and preflight and not preflight.get("ok"):
        print(json.dumps({"success": False, "reason": "preflight_failed", "preflight": preflight}, ensure_ascii=False, indent=2))
        return 1
    root_run_id = f"hetero-{int(time.time())}-{uuid.uuid4().hex[:8]}"
    cases = _load_cases(Path(args.cases))
    if len(cases) != 6:
        print(f"[WARN] expected 6 cases, got {len(cases)}", file=sys.stderr)

    results: List[Dict[str, Any]] = []
    all_run_ids: List[str] = []
    for round_idx in range(1, rounds + 1):
        run_id = f"{root_run_id}-r{round_idx}"
        all_run_ids.append(run_id)
        for c in cases:
            cid = c["case_id"]
            ingest_text = str(c["ingest_text"]).format(run_id=run_id)
            ingest_body = {
                "agent_name": "hetero-autotest-agent",
                "token_key": "tk_rw",
                "request": ingest_text,
                "workspace_id": "hetero-autotest-ws",
                "session_id": f"hetero-{run_id}",
                "task_id": f"{cid}-r{round_idx}",
                "write_back": True,
                "dry_run": False,
            }
            ing = _post_json_with_retry(
                args.base_url, "/api/v1/memory/extended", ingest_body, args.timeout, args.retries
            )
            case_out: Dict[str, Any] = {
                "round": round_idx,
                "run_id": run_id,
                "case_id": cid,
                "shape": c["shape"],
                "ingest_status": ing["status_code"],
                "ingest_ok": ing["status_code"] == 200,
                "ingest_error": ing.get("error"),
                "recalls": [],
                "noise_checks": [],
            }
            for rq in c.get("recall_questions", []):
                q = str(rq["question"]).format(run_id=run_id)
                body = {
                    "agent_name": "hetero-autotest-agent",
                    "token_key": "tk_read",
                    "request": q,
                    "workspace_id": "hetero-autotest-ws",
                    "session_id": f"hetero-{run_id}",
                    "write_back": False,
                    "dry_run": False,
                }
                rr = _post_json_with_retry(
                    args.base_url, "/api/v1/memory/extended", body, args.timeout, args.retries
                )
                blob = _text_blob(rr["json"] if isinstance(rr["json"], dict) else {})
                expected = rq.get("expected_terms", [])
                misses = [t for t in expected if str(t) not in blob]
                matched = len(expected) - len(misses)
                min_hits = max(int(args.min_hits_per_question), (len(expected) + 1) // 2) if expected else 0
                case_out["recalls"].append(
                    {
                        "question": q,
                        "status": rr["status_code"],
                        "error": rr.get("error"),
                        "expected_terms": expected,
                        "missing_terms": misses,
                        "matched_terms": matched,
                        "min_hits_required": min_hits,
                        "ok": rr["status_code"] == 200 and matched >= min_hits,
                    }
                )
            if args.adversarial:
                noise_queries = _build_noise_queries(run_id, rounds)
                random.shuffle(noise_queries)
                for nq in noise_queries:
                    rr = _post_json_with_retry(
                        args.base_url,
                        "/api/v1/memory/extended",
                        {
                            "agent_name": "hetero-autotest-agent",
                            "token_key": "tk_read",
                            "request": nq,
                            "workspace_id": "hetero-autotest-ws",
                            "session_id": f"hetero-{run_id}",
                            "write_back": False,
                            "dry_run": False,
                        },
                        args.timeout,
                        args.retries,
                    )
                    blob = _text_blob(rr["json"] if isinstance(rr["json"], dict) else {})
                    wrong_ids = [rid for rid in all_run_ids if rid != run_id and rid in blob]
                    strict_noise = nq.startswith("仅返回当前 run_id")
                    has_current = run_id in blob
                    case_out["noise_checks"].append(
                        {
                            "question": nq,
                            "status": rr["status_code"],
                            "strict": strict_noise,
                            "has_current_run_id": has_current,
                            "wrong_run_ids_found": wrong_ids,
                            "ok": (
                                rr["status_code"] == 200
                                and (not strict_noise or not wrong_ids)
                            ),
                        }
                    )
            results.append(case_out)

    db_checks: Dict[str, Any] = {}
    if args.mode == "full":
        import asyncio

        pg_conf = default_postgres_conf()
        db_checks["postgres"] = asyncio.run(postgres_evidence(root_run_id, pg_conf))
        qc = default_qdrant_conf()
        db_checks["qdrant"] = qdrant_evidence(root_run_id, qc["host"], qc["port"], qc["collection"])
        nc = default_neo4j_conf()
        db_checks["neo4j"] = neo4j_evidence(root_run_id, nc["uri"], nc["user"], nc["password"], nc["database"])

    total_recalls = sum(len(x["recalls"]) for x in results)
    passed_recalls = sum(1 for x in results for r in x["recalls"] if r["ok"])
    total_noise = sum(
        1 for x in results for r in x.get("noise_checks", []) if r.get("strict")
    )
    passed_noise = sum(
        1 for x in results for r in x.get("noise_checks", []) if r.get("strict") and r["ok"]
    )
    ingest_ok = all(x["ingest_ok"] for x in results)
    recall_rate = 0.0 if total_recalls == 0 else passed_recalls / total_recalls
    noise_rate = 1.0 if total_noise == 0 else passed_noise / total_noise
    db_ok = all(v.get("ok") for v in db_checks.values()) if db_checks else True
    if args.profile == "observe" and db_checks:
        # observe 模式允许单库抖动，重点输出诊断信息
        db_ok = True
    success = ingest_ok and recall_rate >= args.strict_recall_threshold and db_ok and noise_rate >= args.strict_recall_threshold

    failures: List[Dict[str, Any]] = []
    for case in results:
        if not case.get("ingest_ok"):
            failures.append(
                {
                    "type": "ingest",
                    "run_id": case.get("run_id"),
                    "case_id": case.get("case_id"),
                    "status": case.get("ingest_status"),
                    "error": case.get("ingest_error"),
                }
            )
        for r in case.get("recalls", []):
            if not r.get("ok"):
                failures.append(
                    {
                        "type": "recall",
                        "run_id": case.get("run_id"),
                        "case_id": case.get("case_id"),
                        "query": r.get("question"),
                        "missing_terms": r.get("missing_terms"),
                        "status": r.get("status"),
                        "error": r.get("error"),
                    }
                )
        for n in case.get("noise_checks", []):
            if n.get("strict") and not n.get("ok"):
                failures.append(
                    {
                        "type": "noise",
                        "run_id": case.get("run_id"),
                        "case_id": case.get("case_id"),
                        "query": n.get("question"),
                        "wrong_run_ids_found": n.get("wrong_run_ids_found"),
                        "status": n.get("status"),
                    }
                )

    summary = {
        "run_id": root_run_id,
        "rounds": rounds,
        "base_url": args.base_url,
        "mode": args.mode,
        "profile": args.profile,
        "adversarial": bool(args.adversarial),
        "ingest_all_ok": ingest_ok,
        "recall_passed": passed_recalls,
        "recall_total": total_recalls,
        "recall_rate": round(recall_rate, 4),
        "noise_passed": passed_noise,
        "noise_total": total_noise,
        "noise_rate": round(noise_rate, 4),
        "strict_recall_threshold": args.strict_recall_threshold,
        "preflight": preflight,
        "db_checks": db_checks,
        "success": success,
        "failures": failures,
        "cases": results,
    }
    text = json.dumps(summary, ensure_ascii=False, indent=2)
    print(text)
    if args.report:
        report_path = Path(args.report)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(text + "\n", encoding="utf-8")
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
