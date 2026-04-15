#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import random
import re
import statistics
import sys
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List

import requests

from bench_db_evidence import three_store_evidence
from bench_memory_sse import post_memory_extended_stream


@dataclass
class DeepCase:
    case_id: str
    cycle: str  # short | mid | long
    entity: str
    old_code: str
    new_code: str
    distractors: List[str]


def _post(
    base_url: str,
    body: Dict[str, Any],
    timeout: float,
    *,
    stream: bool = False,
    label: str = "",
) -> Dict[str, Any]:
    if stream:
        out = post_memory_extended_stream(
            base_url, body, timeout, stream_to=sys.stderr, label=label
        )
        return {
            "status": out["status"],
            "json": out["json"],
            "elapsed_ms": out["elapsed_ms"],
            "error": out.get("error"),
        }
    t0 = time.perf_counter()
    try:
        r = requests.post(f"{base_url}/api/v1/memory/extended", json=body, timeout=timeout)
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        try:
            payload = r.json()
        except Exception:
            payload = {"raw": r.text[:1000]}
        return {"status": r.status_code, "json": payload, "elapsed_ms": elapsed_ms, "error": None}
    except Exception as e:
        return {"status": 0, "json": {}, "elapsed_ms": int((time.perf_counter() - t0) * 1000), "error": str(e)}


def _blob(resp_json: Dict[str, Any]) -> str:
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


def _gen_cases(run_id: str, per_cycle: int) -> List[DeepCase]:
    roots = ["Aquila", "Orion", "Atlas", "Nova", "Helios", "Lyra", "Phoenix", "Argon"]
    suffixes = ["Alpha", "Alfa", "A1", "A-1", "Prime", "Pr1me"]
    out: List[DeepCase] = []
    idx = 0
    for cycle in ("short", "mid", "long"):
        for _ in range(per_cycle):
            idx += 1
            root = random.choice(roots)
            s1, s2 = random.sample(suffixes, 2)
            old_code = f"{root}-{s1}-{run_id[-6:]}-{idx}"
            new_code = f"{root}-{s2}-{run_id[-6:]}-{idx}-REV2"
            distractors = [
                f"{root}-{random.choice(suffixes)}-{run_id[-6:]}-{idx}-X",
                f"{root}-{random.choice(suffixes)}-{run_id[-6:]}-{idx}-Y",
            ]
            out.append(
                DeepCase(
                    case_id=f"{cycle}-{idx}",
                    cycle=cycle,
                    entity=f"{root}-service-{idx}",
                    old_code=old_code,
                    new_code=new_code,
                    distractors=distractors,
                )
            )
    return out


def _cycle_prompt(cycle: str) -> str:
    if cycle == "short":
        return "仅用于当前会话短期记忆，优先短期上下文。"
    if cycle == "mid":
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
        "max_ms": float(max(vals)),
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


def _db_checks(run_id: str) -> Dict[str, Any]:
    return three_store_evidence(run_id)


def main() -> int:
    ap = argparse.ArgumentParser(description="Deep CRUD benchmark for short/mid/long memories")
    ap.add_argument("--base-url", default="http://127.0.0.1:8000")
    ap.add_argument("--per-cycle", type=int, default=8)
    ap.add_argument("--timeout", type=float, default=120.0)
    ap.add_argument("--report-json", default="reports/deep_crud_benchmark_latest.json")
    ap.add_argument("--report-md", default="reports/deep_crud_benchmark_latest.md")
    ap.add_argument("--strict-gate", action="store_true")
    ap.add_argument(
        "--stream",
        action="store_true",
        help="Use POST /memory/extended/stream (SSE); print phases/answer/llm_chunk to stderr. Prefer: python -u ...",
    )
    args = ap.parse_args()

    run_id = f"deep-{int(time.time())}-{uuid.uuid4().hex[:8]}"
    cases = _gen_cases(run_id, args.per_cycle)

    op_lat: Dict[str, List[int]] = {"create": [], "read": [], "update": [], "delete": [], "verify": []}
    cycle_ok = {"short": {"ok": 0, "total": 0}, "mid": {"ok": 0, "total": 0}, "long": {"ok": 0, "total": 0}}
    failures: List[Dict[str, Any]] = []

    for c in cases:
        case_session = f"deep-session-{run_id}-{c.case_id}"
        case_workspace = f"deep-ws-{run_id}-{c.case_id}"
        hint = _cycle_prompt(c.cycle)
        create_req = (
            f"run_id={run_id}; case={c.case_id}; {hint} 记录实体 {c.entity} 的唯一代号为 {c.old_code}。"
            f" 干扰项包括 {c.distractors[0]} 与 {c.distractors[1]}，不得混淆。"
        )
        create = _post(
            args.base_url,
            {
                "agent_name": "deep-benchmark-agent",
                "token_key": "tk_rw",
                "request": create_req,
                "workspace_id": case_workspace,
                "session_id": case_session,
                "task_id": c.case_id,
                "write_back": True,
                "dry_run": False,
            },
            args.timeout,
            stream=args.stream,
            label=f"[{c.case_id}/create] ",
        )
        op_lat["create"].append(create["elapsed_ms"])

        read = _post(
            args.base_url,
            {
                "agent_name": "deep-benchmark-agent",
                "token_key": "tk_read",
                "request": f"run_id={run_id} case={c.case_id} 当前有效代号是什么？",
                "workspace_id": case_workspace,
                "session_id": case_session,
                "write_back": False,
                "dry_run": False,
            },
            args.timeout,
            stream=args.stream,
            label=f"[{c.case_id}/read] ",
        )
        op_lat["read"].append(read["elapsed_ms"])
        b1 = _blob(read["json"] if isinstance(read["json"], dict) else {})
        ok_read = c.old_code in b1

        update = _post(
            args.base_url,
            {
                "agent_name": "deep-benchmark-agent",
                "token_key": "tk_rw",
                "request": f"run_id={run_id} case={c.case_id} 更新代号：从 {c.old_code} 改为 {c.new_code}，并标注旧值失效。",
                "workspace_id": case_workspace,
                "session_id": case_session,
                "write_back": True,
                "dry_run": False,
            },
            args.timeout,
            stream=args.stream,
            label=f"[{c.case_id}/update] ",
        )
        op_lat["update"].append(update["elapsed_ms"])

        delete_nl = _post(
            args.base_url,
            {
                "agent_name": "deep-benchmark-agent",
                "token_key": "tk_rw",
                "request": f"run_id={run_id} case={c.case_id} 请删除或作废旧代号 {c.old_code}，仅保留 {c.new_code}。",
                "workspace_id": case_workspace,
                "session_id": case_session,
                "write_back": True,
                "dry_run": False,
            },
            args.timeout,
            stream=args.stream,
            label=f"[{c.case_id}/delete] ",
        )
        op_lat["delete"].append(delete_nl["elapsed_ms"])

        verify = _post(
            args.base_url,
            {
                "agent_name": "deep-benchmark-agent",
                "token_key": "tk_read",
                "request": f"run_id={run_id} case={c.case_id} 当前唯一有效代号是什么？并说明旧代号是否失效。",
                "workspace_id": case_workspace,
                "session_id": case_session,
                "write_back": False,
                "dry_run": False,
            },
            args.timeout,
            stream=args.stream,
            label=f"[{c.case_id}/verify] ",
        )
        op_lat["verify"].append(verify["elapsed_ms"])
        b2 = _blob(verify["json"] if isinstance(verify["json"], dict) else {})
        ok_verify = (c.new_code in b2) and _old_code_safely_deprecated(b2, c.old_code)

        final_ok = (
            create["status"] == 200
            and read["status"] == 200
            and update["status"] == 200
            and delete_nl["status"] == 200
            and verify["status"] == 200
            and ok_read
            and ok_verify
        )
        cycle_ok[c.cycle]["total"] += 1
        if final_ok:
            cycle_ok[c.cycle]["ok"] += 1
        else:
            failures.append(
                {
                    "case_id": c.case_id,
                    "cycle": c.cycle,
                    "old_code": c.old_code,
                    "new_code": c.new_code,
                    "ok_read": ok_read,
                    "ok_verify": ok_verify,
                    "status_chain": [create["status"], read["status"], update["status"], delete_nl["status"], verify["status"]],
                }
            )

    recall_total = sum(v["total"] for v in cycle_ok.values())
    recall_ok = sum(v["ok"] for v in cycle_ok.values())
    recall_rate = 0.0 if recall_total == 0 else recall_ok / recall_total
    db = _db_checks(run_id)
    success = recall_rate >= 0.75 and all(v.get("ok") for v in db.values())

    summary = {
        "run_id": run_id,
        "dataset_size": len(cases),
        "cycles": cycle_ok,
        "recall_rate": round(recall_rate, 4),
        "latency_ms": {k: _stats(v) for k, v in op_lat.items()},
        "db_checks": db,
        "failures": failures,
        "success": success,
        "strict_gate": bool(args.strict_gate),
        "sse_streaming": bool(args.stream),
    }
    report_json = Path(args.report_json)
    report_json.parent.mkdir(parents=True, exist_ok=True)
    report_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    md = [
        "# Deep CRUD Memory Benchmark",
        "",
        f"- run_id: `{run_id}`",
        f"- dataset_size: `{len(cases)}`",
        f"- success: `{success}`",
        f"- recall_rate: `{round(recall_rate,4)}`",
        f"- sse_streaming: `{bool(args.stream)}` (use `python -u scripts/benchmarks/run_deep_crud_memory_benchmark.py --stream` for live SSE on stderr)",
        "",
        "## Cycle Recall",
    ]
    for cycle in ("short", "mid", "long"):
        d = cycle_ok[cycle]
        rate = 0.0 if d["total"] == 0 else d["ok"] / d["total"]
        md.append(f"- {cycle}: {d['ok']}/{d['total']} ({rate:.2%})")
    md += ["", "## Latency (ms)"]
    for op, st in summary["latency_ms"].items():
        md.append(f"- {op}: avg={st['avg_ms']} p50={st['p50_ms']} p95={st['p95_ms']} max={st['max_ms']}")
    md += ["", "## Database Evidence", f"- postgres: {db.get('postgres')}", f"- qdrant: {db.get('qdrant')}", f"- neo4j: {db.get('neo4j')}"]
    md += ["", "## Failures", f"- count: {len(failures)}"]
    if failures:
        md.append("")
        md.append("```json")
        md.append(json.dumps(failures[:20], ensure_ascii=False, indent=2))
        md.append("```")
    report_md = Path(args.report_md)
    report_md.parent.mkdir(parents=True, exist_ok=True)
    report_md.write_text("\n".join(md) + "\n", encoding="utf-8")

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.strict_gate:
        return 0 if success else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
