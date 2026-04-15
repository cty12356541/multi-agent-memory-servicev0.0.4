#!/usr/bin/env python3
"""Visualize SSE streaming with timeline and chunk cadence."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

try:
    import httpx
except ImportError:
    print("Please install dependency: pip install httpx", file=sys.stderr)
    raise SystemExit(1)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Visually inspect SSE streaming token/chunk cadence."
    )
    p.add_argument(
        "--base-url",
        default=os.environ.get("BLACKBOX_BASE_URL", "http://127.0.0.1:8000").rstrip("/"),
        help="API base URL",
    )
    p.add_argument(
        "--path",
        default="/api/v1/memory/stream",
        choices=["/api/v1/memory/stream", "/api/v1/memory/extended/stream"],
        help="SSE endpoint path",
    )
    p.add_argument(
        "--request",
        default="请根据当前记忆给出 3 条要点，并解释每条依据。",
        help="Request text sent to memory API",
    )
    p.add_argument("--agent-name", default="stream-visualizer")
    p.add_argument("--token-key", default="tk_read")
    p.add_argument("--workspace-id", default="ws-stream-visual")
    p.add_argument("--session-id", default="stream-visual-session")
    p.add_argument("--read-timeout", type=float, default=120.0)
    p.add_argument(
        "--show-answer-live",
        action="store_true",
        help="Print answer chunks as they arrive",
    )
    return p.parse_args()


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
    first_event_at = None
    first_answer_at = None
    last_answer_at = None
    answer_text = ""
    event_count = 0
    answer_chunks = 0

    print(f"POST {url}")
    print(f"request={args.request!r}")
    print("-" * 72)

    with httpx.Client(timeout=timeout, trust_env=False) as client:
        with client.stream("POST", url, json=body) as resp:
            if resp.status_code != 200:
                preview = (resp.text or "")[:2000]
                print(f"HTTP {resp.status_code}: {preview}", file=sys.stderr)
                return 1

            buffer = ""
            for chunk in resp.iter_text():
                buffer += chunk
                while "\n\n" in buffer:
                    frame, buffer = buffer.split("\n\n", 1)
                    frame = frame.strip()
                    if not frame.startswith("data:"):
                        continue
                    payload = frame[5:].strip()
                    if not payload:
                        continue
                    now = time.perf_counter()
                    elapsed_ms = int((now - t0) * 1000)

                    try:
                        ev = json.loads(payload)
                    except json.JSONDecodeError:
                        print(f"[{elapsed_ms:6} ms] invalid-json {payload[:120]!r}")
                        continue

                    event_count += 1
                    event_name = ev.get("event", "unknown")
                    if first_event_at is None:
                        first_event_at = now

                    if event_name == "answer":
                        txt = ev.get("text", "")
                        answer_chunks += 1
                        answer_text += txt
                        gap_ms = (
                            int((now - last_answer_at) * 1000)
                            if last_answer_at is not None
                            else -1
                        )
                        if first_answer_at is None:
                            first_answer_at = now
                        last_answer_at = now

                        print(
                            f"[{elapsed_ms:6} ms] answer "
                            f"chunk#{answer_chunks:<3} len={len(txt):<3} "
                            f"total={len(answer_text):<4} "
                            f"gap={gap_ms if gap_ms >= 0 else 'N/A'}ms"
                        )
                        if args.show_answer_live and txt:
                            print(f"           + {txt!r}")
                    elif event_name == "final":
                        final_answer = (ev.get("response") or {}).get("answer", "")
                        print(
                            f"[{elapsed_ms:6} ms] final  "
                            f"answer_len={len(final_answer)} events={event_count}"
                        )
                    else:
                        brief = json.dumps(ev, ensure_ascii=False)[:180]
                        print(f"[{elapsed_ms:6} ms] {event_name:<6} {brief}")

    print("-" * 72)
    if first_event_at is not None:
        print(f"first_event_latency: {int((first_event_at - t0) * 1000)} ms")
    if first_answer_at is not None:
        print(f"first_answer_latency: {int((first_answer_at - t0) * 1000)} ms")
        print(
            f"time_from_first_answer_to_end: "
            f"{int((time.perf_counter() - first_answer_at) * 1000)} ms"
        )
    else:
        print("No answer chunk received. (Only phase/log/final or request failed.)")
    print(f"answer_chunks: {answer_chunks}, answer_total_chars: {len(answer_text)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
