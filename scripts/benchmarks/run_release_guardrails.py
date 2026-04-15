#!/usr/bin/env python3
"""Run release guardrail checks and emit machine-readable summary."""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import List


@dataclass
class CheckResult:
    name: str
    command: List[str]
    return_code: int
    duration_seconds: float
    passed: bool
    stdout: str
    stderr: str


def _run_check(name: str, command: List[str]) -> CheckResult:
    started = datetime.now(timezone.utc)
    proc = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    ended = datetime.now(timezone.utc)
    duration = (ended - started).total_seconds()
    return CheckResult(
        name=name,
        command=command,
        return_code=proc.returncode,
        duration_seconds=duration,
        passed=proc.returncode == 0,
        stdout=proc.stdout,
        stderr=proc.stderr,
    )


def _write_report(results: List[CheckResult], report_dir: Path) -> Path:
    report_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    report_path = report_dir / f"release_guardrails_{ts}.json"
    latest_path = report_dir / "release_guardrails_latest.json"

    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "total": len(results),
        "passed": sum(1 for r in results if r.passed),
        "failed": sum(1 for r in results if not r.passed),
        "checks": [asdict(r) for r in results],
    }
    report_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    latest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return report_path


def main() -> int:
    checks = [
        (
            "unit_guardrails",
            [sys.executable, "-m", "pytest", "tests/unit/test_memory_router_guardrails.py", "-q"],
        ),
        (
            "integration_timeout",
            [sys.executable, "-m", "pytest", "tests/integration/test_api_request_timeout.py", "-q"],
        ),
    ]

    print("== Release Guardrails ==")
    results: List[CheckResult] = []
    for name, command in checks:
        print(f"[RUN] {name}: {' '.join(command)}")
        result = _run_check(name, command)
        results.append(result)
        status = "PASS" if result.passed else "FAIL"
        print(f"[{status}] {name} ({result.duration_seconds:.2f}s)")

    report_path = _write_report(results, Path("reports"))
    all_passed = all(r.passed for r in results)
    print(f"\nReport: {report_path}")
    print("Overall:", "PASS" if all_passed else "FAIL")

    if not all_passed:
        print("\nFailed checks:")
        for r in results:
            if not r.passed:
                print(f"- {r.name} (code={r.return_code})")
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
