#!/usr/bin/env python3
"""
True SSE client for POST /api/v1/memory/extended/stream.

Prints phases, answer deltas, llm_chunk, and log lines to a text stream as they arrive
(use stderr so JSON reports on stdout stay parseable; run with ``python -u`` for line buffering).
"""
from __future__ import annotations

import json
import sys
import time
from typing import Any, Dict, Optional, TextIO

import httpx

STREAM_PATH = "/api/v1/memory/extended/stream"


def post_memory_extended_stream(
    base_url: str,
    body: Dict[str, Any],
    timeout: float,
    *,
    stream_to: Optional[TextIO] = None,
    label: str = "",
) -> Dict[str, Any]:
    """
    Consume Server-Sent Events until ``final`` or ``error``.

    Returns the same shape as blocking ``requests`` helpers:
    ``status``, ``json`` (full MemoryResponse dict on success), ``elapsed_ms``, ``error``, ``timing_ms``.
    """
    url = f"{base_url.rstrip('/')}{STREAM_PATH}"
    t0 = time.perf_counter()
    out: Dict[str, Any] = {
        "status": 0,
        "json": {},
        "elapsed_ms": 0,
        "error": None,
        "timing_ms": {},
    }
    buf = ""
    prefix = label or ""
    io = stream_to
    req_preview = str(body.get("request", ""))[:280].replace("\n", "\\n")
    in_answer = False

    if io:
        print(f"\n{prefix}--- [IN] request preview ---\n{req_preview}\n{prefix}--- [SSE] ---", file=io, flush=True)

    try:
        httpx_timeout = httpx.Timeout(30.0, read=timeout)
        with httpx.Client(timeout=httpx_timeout, trust_env=False) as client:
            with client.stream("POST", url, json=body) as resp:
                out["status"] = resp.status_code
                if resp.status_code != 200:
                    raw = resp.read() or b""
                    out["error"] = raw[:800].decode("utf-8", errors="replace")
                    out["elapsed_ms"] = int((time.perf_counter() - t0) * 1000)
                    if io:
                        print(f"{prefix}[HTTP] status={resp.status_code} body={out['error'][:400]}", file=io, flush=True)
                    return out

                for chunk in resp.iter_text():
                    buf += chunk
                    while "\n\n" in buf:
                        frame, buf = buf.split("\n\n", 1)
                        frame = frame.strip()
                        if not frame.startswith("data:"):
                            continue
                        raw_json = frame[5:].strip()
                        if not raw_json:
                            continue
                        try:
                            ev: Dict[str, Any] = json.loads(raw_json)
                        except json.JSONDecodeError:
                            continue

                        et = ev.get("event")
                        if et == "ping":
                            continue
                        if et == "phase":
                            if in_answer and io:
                                print(file=io, flush=True)
                                in_answer = False
                            if io:
                                meta = ev.get("data") or {}
                                meta_s = json.dumps(meta, ensure_ascii=False)[:300]
                                print(f"{prefix}[phase] {ev.get('name')} {meta_s}", file=io, flush=True)
                        elif et == "answer":
                            if io:
                                if not in_answer:
                                    print(f"{prefix}[answer] ", end="", file=io, flush=True)
                                    in_answer = True
                                print(ev.get("text") or "", end="", file=io, flush=True)
                        elif et == "llm_chunk":
                            if in_answer and io:
                                print(file=io, flush=True)
                                in_answer = False
                            if io:
                                print(f"{prefix}[llm_chunk] {ev.get('text') or ''}", file=io, flush=True)
                        elif et == "log":
                            if in_answer and io:
                                print(file=io, flush=True)
                                in_answer = False
                            if io:
                                print(
                                    f"{prefix}[log][{ev.get('level')}] {ev.get('message') or ''}",
                                    file=io,
                                    flush=True,
                                )
                        elif et == "final":
                            if in_answer and io:
                                print(file=io, flush=True)
                                in_answer = False
                            fr = ev.get("response")
                            if isinstance(fr, dict):
                                out["json"] = fr
                        elif et == "error":
                            if in_answer and io:
                                print(file=io, flush=True)
                                in_answer = False
                            out["error"] = str(ev.get("detail") or ev)
                            out["status"] = 502
                            if io:
                                print(f"{prefix}[error] {out['error']}", file=io, flush=True)

                if in_answer and io:
                    print(file=io, flush=True)
    except Exception as e:
        out["error"] = str(e)
        if io:
            print(f"{prefix}[exception] {e}", file=sys.stderr, flush=True)

    if out["status"] == 200 and not out.get("error") and not out.get("json"):
        out["error"] = "stream closed without final event"
        out["status"] = 502

    out["elapsed_ms"] = int((time.perf_counter() - t0) * 1000)
    payload = out["json"]
    if isinstance(payload, dict):
        trace = payload.get("trace") or {}
        timing_ms = trace.get("timing_ms") if isinstance(trace, dict) else {}
        if isinstance(timing_ms, dict):
            out["timing_ms"] = {k: int(v) for k, v in timing_ms.items() if isinstance(v, (int, float))}
    return out
