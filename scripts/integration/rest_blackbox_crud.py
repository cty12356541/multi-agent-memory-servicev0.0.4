#!/usr/bin/env python3
"""
无 pytest、无前端的 REST 黑盒：直连 API，覆盖健康检查、鉴权、只读/扩展体、
以及「写→读→改→删意图→再读」类 CRUD 语义链（与 tests/e2e 场景一致，但不挂整轮 pytest）。

用法:
  python scripts/integration/rest_blackbox_crud.py --quick
  python scripts/integration/rest_blackbox_crud.py --base-url http://127.0.0.1:8000 --rounds 2 --read-timeout 90

  --quick  仅健康检查 + 非法 token + 一次只读 memory（短超时），用于「长时间无反应」时的快速探活。
  进度行在 stderr；最终汇总在 stdout（JSON）。PowerShell 若误报 NativeCommandError，可用 cmd /c 运行或 2>$null。

环境变量（可选）:
  BLACKBOX_BASE_URL   默认 http://127.0.0.1:8000
  BLACKBOX_CONNECT_TIMEOUT_SEC  默认 5
  BLACKBOX_READ_TIMEOUT_SEC     默认 90（单次 memory 请求读超时）
  BLACKBOX_ROUNDS     默认 1
  BLACKBOX_PAUSE_SEC  每轮 CRUD 步之间停顿，默认 0.3
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Tuple

try:
    import httpx
except ImportError:
    print("需要 httpx: pip install httpx", file=sys.stderr)
    sys.exit(1)


_DEFAULT_READ_TIMEOUT = 90.0

TOKEN_READ = "tk_read"
TOKEN_RW = "tk_rw"
WS = "rest-blackbox-ws"
SESSION = "rest-blackbox-session"
TASK = "rest-blackbox-task"
AGENT = "rest-blackbox-agent"


@dataclass
class StepResult:
    phase: str
    method: str
    path: str
    status_code: int
    elapsed_ms: int
    ok: bool
    error: Optional[str] = None
    answer_preview: Optional[str] = None


def _preview(j: Any, max_len: int = 160) -> Optional[str]:
    if not isinstance(j, dict):
        return None
    a = j.get("answer")
    if isinstance(a, str) and a.strip():
        s = a.strip().replace("\n", " ")
        return s[:max_len] + ("…" if len(s) > max_len else "")
    return None


def _one(
    client: httpx.Client,
    phase: str,
    method: str,
    path: str,
    json_body: Any = None,
) -> StepResult:
    t0 = time.perf_counter()
    err: Optional[str] = None
    code = 0
    preview: Optional[str] = None
    try:
        if method.upper() == "GET":
            r = client.get(path)
        else:
            r = client.post(path, json=json_body)
        code = r.status_code
        ct = (r.headers.get("content-type") or "").lower()
        if "json" in ct and r.content:
            try:
                preview = _preview(r.json())
            except Exception:
                preview = None
        ok = code < 500
    except httpx.TimeoutException as e:
        err = f"timeout: {e}"
        ok = False
    except httpx.RequestError as e:
        err = str(e)
        ok = False
    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    return StepResult(
        phase=phase,
        method=method.upper(),
        path=path,
        status_code=code,
        elapsed_ms=elapsed_ms,
        ok=ok and err is None,
        error=err,
        answer_preview=preview,
    )


def run_quick(client: httpx.Client) -> List[StepResult]:
    """短链路：无 extended CRUD，读超时由外层 Client 控制。"""
    out: List[StepResult] = []
    out.append(_one(client, "GET_root", "GET", "/"))
    out.append(_one(client, "GET_health", "GET", "/api/v1/health"))
    out.append(
        _one(
            client,
            "POST_memory_invalid_token",
            "POST",
            "/api/v1/memory",
            {"agent_name": "x", "token_key": "tk_no_such", "request": "y"},
        )
    )
    out.append(
        _one(
            client,
            "POST_memory_read_smoke",
            "POST",
            "/api/v1/memory",
            {
                "agent_name": AGENT,
                "token_key": TOKEN_READ,
                "request": "ping: reply in one short sentence.",
            },
        )
    )
    return out


def run_round(
    client: httpx.Client,
    marker: str,
    pause: float,
) -> List[StepResult]:
    out: List[StepResult] = []
    session = f"{SESSION}-{marker}"
    workspace = f"{WS}-{marker}"

    out.append(_one(client, "GET_root", "GET", "/"))
    out.append(_one(client, "GET_health", "GET", "/api/v1/health"))

    out.append(
        _one(
            client,
            "POST_memory_invalid_token",
            "POST",
            "/api/v1/memory",
            {"agent_name": "x", "token_key": "tk_no_such", "request": "y"},
        )
    )

    out.append(
        _one(
            client,
            "POST_memory_read_smoke",
            "POST",
            "/api/v1/memory",
            {
                "agent_name": AGENT,
                "token_key": TOKEN_READ,
                "request": "用一句话说明当前是否能访问记忆库。",
            },
        )
    )

    out.append(
        _one(
            client,
            "POST_extended_dry_run",
            "POST",
            "/api/v1/memory/extended",
            {
                "agent_name": AGENT,
                "token_key": TOKEN_RW,
                "request": "仅规划：若要写入一条测试笔记应写到哪里？",
                "workspace_id": workspace,
                "session_id": session,
                "dry_run": True,
                "write_back": True,
            },
        )
    )

    # --- CRUD 语义链（自然语言；无独立 REST DELETE）---
    create_body = {
        "agent_name": AGENT,
        "token_key": TOKEN_RW,
        "request": (
            f"请记住事实（团队规则）：会话 {session} 下项目代号 {marker}，优先级高；"
            f"English anchor: REST blackbox marker {marker}."
        ),
        "workspace_id": workspace,
        "session_id": session,
        "task_id": TASK,
        "request_id": f"req-c-{marker}",
        "dry_run": False,
        "write_back": True,
    }
    time.sleep(pause)
    out.append(_one(client, "CRUD_create", "POST", "/api/v1/memory/extended", create_body))

    time.sleep(pause)
    read_body = {
        "agent_name": AGENT,
        "token_key": TOKEN_READ,
        "request": f"在会话 {session} 中，项目代号是什么？若记得英文 anchor 请包含。",
        "workspace_id": workspace,
        "session_id": session,
        "task_id": TASK,
        "request_id": f"req-r1-{marker}",
        "write_back": False,
        "dry_run": False,
    }
    out.append(_one(client, "CRUD_read", "POST", "/api/v1/memory/extended", read_body))

    time.sleep(pause)
    rev = f"{marker}-REV2"
    update_body = {
        "agent_name": AGENT,
        "token_key": TOKEN_RW,
        "request": (
            f"更新：会话 {session} 下将项目代号从 {marker} 改为 {rev}，"
            f"原因注明为 REST 黑盒脚本更新。"
        ),
        "workspace_id": workspace,
        "session_id": session,
        "task_id": TASK,
        "request_id": f"req-u-{marker}",
        "dry_run": False,
        "write_back": True,
    }
    out.append(_one(client, "CRUD_update", "POST", "/api/v1/memory/extended", update_body))

    time.sleep(pause)
    del_body = {
        "agent_name": AGENT,
        "token_key": TOKEN_RW,
        "request": (
            f"请作废或删除会话 {session} 中与测试代号 {marker} 相关的旧条目，"
            f"仅保留 {rev} 为有效代号（若不支持物理删除请说明效果）。"
        ),
        "workspace_id": workspace,
        "session_id": session,
        "task_id": TASK,
        "request_id": f"req-d-{marker}",
        "dry_run": False,
        "write_back": True,
    }
    out.append(_one(client, "CRUD_delete_nl", "POST", "/api/v1/memory/extended", del_body))

    time.sleep(pause)
    read2_body = {
        "agent_name": AGENT,
        "token_key": TOKEN_READ,
        "request": f"会话 {session} 当前有效的项目代号是什么？",
        "workspace_id": workspace,
        "session_id": session,
        "task_id": TASK,
        "request_id": f"req-r2-{marker}",
        "write_back": False,
        "dry_run": False,
    }
    out.append(_one(client, "CRUD_read_verify", "POST", "/api/v1/memory/extended", read2_body))

    return out


def main() -> int:
    p = argparse.ArgumentParser(description="REST blackbox CRUD smoke (no pytest)")
    p.add_argument(
        "--quick",
        action="store_true",
        help="仅探活 + 鉴权 + 一次只读（适合快速验证，不经 CRUD 全链路）",
    )
    p.add_argument(
        "--base-url",
        default=os.environ.get("BLACKBOX_BASE_URL", "http://127.0.0.1:8000").rstrip("/"),
    )
    p.add_argument(
        "--rounds",
        type=int,
        default=int(os.environ.get("BLACKBOX_ROUNDS", "1")),
        help="重复完整场景轮数",
    )
    p.add_argument(
        "--read-timeout",
        type=float,
        default=float(os.environ.get("BLACKBOX_READ_TIMEOUT_SEC", str(_DEFAULT_READ_TIMEOUT))),
        help="单次请求的读超时（秒）；与 --quick 联用时若仍为默认值则自动改为 25",
    )
    p.add_argument(
        "--connect-timeout",
        type=float,
        default=float(os.environ.get("BLACKBOX_CONNECT_TIMEOUT_SEC", "5")),
    )
    p.add_argument(
        "--pause",
        type=float,
        default=float(os.environ.get("BLACKBOX_PAUSE_SEC", "0.3")),
    )
    p.add_argument(
        "--json-out",
        default="",
        help="将汇总写入该路径（JSON）",
    )
    args = p.parse_args()
    if args.quick and abs(args.read_timeout - _DEFAULT_READ_TIMEOUT) < 0.01:
        args.read_timeout = float(
            os.environ.get("BLACKBOX_QUICK_READ_TIMEOUT_SEC", "25")
        )

    timeout = httpx.Timeout(
        connect=args.connect_timeout,
        read=args.read_timeout,
        write=args.connect_timeout,
        pool=args.connect_timeout,
    )

    all_rounds: List[Dict[str, Any]] = []
    hard_fail = False

    n_rounds = max(1, int(args.rounds))
    if args.quick:
        n_rounds = 1

    def _log_step(s: StepResult, rnd: int) -> None:
        msg = (
            f"[blackbox] R{rnd} {s.phase} {s.method} {s.status_code} {s.elapsed_ms}ms"
            + (f" err={s.error}" if s.error else "")
        )
        print(msg, file=sys.stderr, flush=True)

    with httpx.Client(base_url=args.base_url, timeout=timeout, trust_env=False) as client:
        for r in range(1, n_rounds + 1):
            marker = f"RB-{int(time.time())}-{uuid.uuid4().hex[:8]}"
            if args.quick:
                steps = run_quick(client)
            else:
                steps = run_round(client, marker, args.pause)
            for s in steps:
                _log_step(s, r)
            round_ok = all(s.ok for s in steps[:2])  # root + health must pass
            if not round_ok:
                hard_fail = True
            all_rounds.append(
                {
                    "round": r,
                    "marker": marker,
                    "mode": "quick" if args.quick else "full_crud",
                    "steps": [asdict(s) for s in steps],
                    "round_contract_ok": round_ok,
                }
            )

    summary = {
        "base_url": args.base_url,
        "rounds_requested": n_rounds,
        "rounds_completed": len(all_rounds),
        "connect_timeout_sec": args.connect_timeout,
        "read_timeout_sec": args.read_timeout,
        "rounds_detail": all_rounds,
        "issues": [],
    }

    for rd in all_rounds:
        for s in rd["steps"]:
            if not s["ok"]:
                summary["issues"].append(
                    f"R{rd['round']} {s['phase']}: {s.get('error') or s['status_code']}"
                )
            elif s["status_code"] >= 500:
                summary["issues"].append(
                    f"R{rd['round']} {s['phase']}: HTTP {s['status_code']}"
                )

    text = json.dumps(summary, ensure_ascii=False, indent=2)
    print(text)
    if args.json_out:
        path = os.path.abspath(args.json_out)
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text + "\n")
        print(f"\nWrote: {path}", file=sys.stderr)

    return 1 if hard_fail or summary["issues"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
