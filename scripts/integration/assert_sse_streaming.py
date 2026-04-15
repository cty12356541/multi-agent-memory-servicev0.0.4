#!/usr/bin/env python3
"""Automated SSE streaming assertion (pass/fail with exit code)."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from typing import Any

import httpx


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Assert true SSE answer streaming.")
    p.add_argument(
        "--base-url",
        default=os.environ.get("BLACKBOX_BASE_URL", "http://127.0.0.1:8000").rstrip("/"),
    )
    p.add_argument(
        "--path",
        default="/api/v1/memory/stream",
        choices=["/api/v1/memory/stream", "/api/v1/memory/extended/stream"],
    )
    p.add_argument("--request", default="请结合记忆给我一个分点回答。")
    p.add_argument("--agent-name", default="stream-assert")
    p.add_argument("--token-key", default="tk_read")
    p.add_argument("--workspace-id", default="ws-stream-assert")
    p.add_argument("--session-id", default="stream-assert-session")
    p.add_argument("--read-timeout", type=float, default=120.0)
    p.add_argument("--min-answer-chunks", type=int, default=2)
    return p.parse_args()


def collect_events(resp: httpx.Response) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    buf = ""
    for chunk in resp.iter_text():
        buf += chunk
        while "\n\n" in buf:
            frame, buf = buf.split("\n\n", 1)
            frame = frame.strip()
            if not frame.startswith("data:"):
                continue
            raw = frame[5:].strip()
            if not raw:
                continue
            events.append(json.loads(raw))
    return events


def fail(msg: str) -> int:
    print(f"[FAIL] {msg}", file=sys.stderr)
    return 1


def main() -> int:
    args = parse_args()
    url = f"{args.base_url}{args.path}"
    body = {
        "agent_name": args.agent_name,
        "token_key": args.token_key,
        "request": args.request,
        "workspace_id": args.workspace_id,
        "session_id": args.session_id,
        "write_back": False,
        "dry_run": False,
    }
    timeout = httpx.Timeout(10.0, read=args.read_timeout)
    t0 = time.perf_counter()
    with httpx.Client(timeout=timeout, trust_env=False) as client:
        with client.stream("POST", url, json=body) as resp:
            if resp.status_code != 200:
                return fail(f"HTTP {resp.status_code}: {(resp.text or '')[:500]}")
            events = collect_events(resp)
    elapsed_ms = int((time.perf_counter() - t0) * 1000)

    if not events:
        return fail("No SSE events received")
    if any(e.get("event") == "error" for e in events):
        err = next(e for e in events if e.get("event") == "error")
        return fail(f"Received error event: {err}")

    answer_events = [e for e in events if e.get("event") == "answer"]
    final_events = [e for e in events if e.get("event") == "final"]
    if len(answer_events) < args.min_answer_chunks:
        return fail(
            f"Insufficient answer chunks: got {len(answer_events)}, expected >= {args.min_answer_chunks}"
        )
    if not final_events:
        return fail("Missing final event")

    first_answer_idx = next(i for i, e in enumerate(events) if e.get("event") == "answer")
    first_final_idx = next(i for i, e in enumerate(events) if e.get("event") == "final")
    if not first_answer_idx < first_final_idx:
        return fail("first answer event is not before final event")

    streamed_answer = "".join(e.get("text", "") for e in answer_events)
    final_answer = final_events[-1].get("response", {}).get("answer", "")
    if streamed_answer != final_answer:
        return fail(
            f"Streamed answer mismatch final answer: stream_len={len(streamed_answer)}, final_len={len(final_answer)}"
        )

    print(
        "[PASS] true streaming verified "
        f"(events={len(events)}, answer_chunks={len(answer_events)}, elapsed_ms={elapsed_ms})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
