#!/usr/bin/env python3
"""Consume ``POST /api/v1/memory/extended/stream`` (SSE) and print events — 验证流式不「假死」."""

from __future__ import annotations

import argparse
import json
import os
import sys

try:
    import httpx
except ImportError:
    print("pip install httpx", file=sys.stderr)
    sys.exit(1)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument(
        "--base-url",
        default=os.environ.get("BLACKBOX_BASE_URL", "http://127.0.0.1:8000").rstrip("/"),
    )
    p.add_argument(
        "--read-timeout",
        type=float,
        default=float(os.environ.get("BLACKBOX_READ_TIMEOUT_SEC", "120")),
    )
    args = p.parse_args()

    body = {
        "agent_name": "sse-test-agent",
        "token_key": "tk_read",
        "request": "用两三句话概括：若记忆库为空，你会如何回答用户？",
        "workspace_id": "sse-test-ws",
        "session_id": "sse-session-1",
        "write_back": False,
        "dry_run": False,
    }
    paths = (
        "/api/v1/memory/stream",
        "/api/v1/memory/extended/stream",
    )
    timeout = httpx.Timeout(10.0, read=args.read_timeout)
    n = 0
    with httpx.Client(timeout=timeout, trust_env=False) as client:
        chosen = None
        for path in paths:
            url = f"{args.base_url}{path}"
            with client.stream("POST", url, json=body) as r:
                if r.status_code == 404:
                    r.read()
                    continue
                if r.status_code != 200:
                    r.read()
                    preview = (r.text or "")[:2000]
                    print(url, r.status_code, preview, file=sys.stderr)
                    return 1
                chosen = url
                buf = ""
                for chunk in r.iter_text():
                    buf += chunk
                    while "\n\n" in buf:
                        line, buf = buf.split("\n\n", 1)
                        line = line.strip()
                        if not line.startswith("data:"):
                            continue
                        raw = line[5:].strip()
                        try:
                            ev = json.loads(raw)
                        except json.JSONDecodeError:
                            print("skip", raw[:80], file=sys.stderr)
                            continue
                        n += 1
                        kind = ev.get("event")
                        if kind == "answer":
                            print(end=ev.get("text", ""), flush=True)
                        else:
                            print(
                                f"\n[{n}] {kind}",
                                json.dumps(ev, ensure_ascii=False)[:500],
                                flush=True,
                            )
                break

        if chosen is None:
            print(
                "404: 未找到流式路由。请确认已部署当前代码并重启 API，例如:\n"
                "  uvicorn app.main:app --reload --host 127.0.0.1 --port 8000\n"
                "尝试路径: " + ", ".join(paths),
                file=sys.stderr,
            )
            return 1
        # 写 stdout，避免 Windows PowerShell 将 stderr 误判为失败退出码
        print(f"\n--- URL={chosen} events≈{n} ---", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
