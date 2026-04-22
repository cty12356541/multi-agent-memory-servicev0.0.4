"""
ts1/performance/report_hooks.py — Pytest hooks for automatic test result collection.

This module provides pytest hooks that automatically collect test results
from ALL test tiers (unit, integration, e2e, performance, security) and
write a unified JSON report at the end of the test session.

Usage in conftest.py::

    pytest_plugins = ["ts1.performance.report_hooks"]

Or activate via pytest flag::

    pytest --report-json=reports/test_report.json

The generated JSON report contains:
- Per-test results (name, status, duration, markers, error details)
- Tier-level aggregation (unit/integration/e2e/performance/security)
- Performance metrics (if LatencyStats was used)
- Summary with pass/fail/skip/error counts
"""

from __future__ import annotations

import json
import platform
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------


@dataclass
class TestResult:
    """Single test result."""

    node_id: str
    name: str
    tier: str  # unit / integration / e2e / performance / security
    status: str  # passed / failed / skipped / error
    duration_s: float = 0.0
    markers: List[str] = field(default_factory=list)
    error_message: str = ""
    error_traceback: str = ""
    perf_stats: Optional[Dict[str, Any]] = None  # from LatencyStats.to_dict()


@dataclass
class ReportCollector:
    """Collects all test results during a session."""

    results: List[TestResult] = field(default_factory=list)
    session_start: float = 0.0
    session_end: float = 0.0
    python_version: str = ""
    platform_info: str = ""

    def add(self, result: TestResult) -> None:
        self.results.append(result)

    def summary(self) -> Dict[str, Any]:
        total = len(self.results)
        by_status = {"passed": 0, "failed": 0, "skipped": 0, "error": 0}
        by_tier: Dict[str, Dict[str, int]] = {}

        for r in self.results:
            by_status[r.status] = by_status.get(r.status, 0) + 1
            if r.tier not in by_tier:
                by_tier[r.tier] = {"passed": 0, "failed": 0, "skipped": 0, "error": 0, "total": 0}
            by_tier[r.tier][r.status] = by_tier[r.tier].get(r.status, 0) + 1
            by_tier[r.tier]["total"] += 1

        duration = self.session_end - self.session_start if self.session_end else 0

        return {
            "total": total,
            "by_status": by_status,
            "by_tier": by_tier,
            "pass_rate": by_status["passed"] / total if total else 0.0,
            "session_duration_s": round(duration, 2),
        }

    def to_report(self) -> Dict[str, Any]:
        """Generate the full report dict."""
        return {
            "schema_version": "1.0",
            "report_type": "ts1_full_suite",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "environment": {
                "python_version": self.python_version or platform.python_version(),
                "platform": self.platform_info or platform.platform(),
                "argv": sys.argv,
            },
            "summary": self.summary(),
            "tests": [
                {
                    "node_id": r.node_id,
                    "name": r.name,
                    "tier": r.tier,
                    "status": r.status,
                    "duration_s": round(r.duration_s, 4),
                    "markers": r.markers,
                    "error_message": r.error_message,
                    "perf_stats": r.perf_stats,
                }
                for r in self.results
            ],
            "performance_summary": self._perf_summary(),
        }

    def _perf_summary(self) -> Dict[str, Any]:
        """Extract performance-specific summary from tests that had perf_stats."""
        perf_results = [r for r in self.results if r.perf_stats]
        if not perf_results:
            return {}
        return {
            "endpoints_tested": len(perf_results),
            "endpoints": [r.perf_stats for r in perf_results],
        }


# Global collector instance
_collector = ReportCollector()


def _sanitize_dict(d: dict) -> dict:
    """Recursively convert non-serializable values in a dict."""
    out = {}
    for k, v in d.items():
        if hasattr(v, "to_dict"):
            out[k] = v.to_dict()
        elif isinstance(v, dict):
            out[k] = _sanitize_dict(v)
        elif isinstance(v, (str, int, float, bool, type(None))):
            out[k] = v
        elif isinstance(v, list):
            out[k] = [
                item.to_dict()
                if hasattr(item, "to_dict")
                else _sanitize_dict(item)
                if isinstance(item, dict)
                else item
                for item in v
            ]
        else:
            out[k] = str(v)
    return out


def _classify_tier(node_id: str) -> str:
    """Classify a test node into its tier based on path."""
    nid = node_id.replace("\\", "/")
    if "/unit/" in nid:
        return "unit"
    if "/integration/" in nid:
        return "integration"
    if "/e2e/" in nid:
        return "e2e"
    if "/performance/" in nid:
        return "performance"
    if "/security/" in nid:
        return "security"
    return "unknown"


def _get_markers(item: pytest.Item) -> List[str]:
    """Extract marker names from a test item."""
    return [m.name for m in item.iter_markers()]


# ---------------------------------------------------------------------------
# Pytest hooks
# ---------------------------------------------------------------------------


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("ts1-report", "TS1 Test Report")
    group.addoption(
        "--report-json",
        action="store",
        default="reports/ts1_report.json",
        help="Path to write the unified JSON report (default: reports/ts1_report.json)",
    )
    group.addoption(
        "--report-md",
        action="store",
        default="",
        help="Path to write the Markdown report (default: no MD report)",
    )


def pytest_sessionstart(session: pytest.Session) -> None:
    _collector.session_start = time.monotonic()
    _collector.python_version = platform.python_version()
    _collector.platform_info = platform.platform()


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    """Collect results at the 'call' phase (actual test execution)."""
    if report.when != "call":
        return

    status = "passed" if report.passed else ("failed" if report.failed else "skipped")
    error_msg = ""
    if report.failed and report.longrepr:
        # longrepr can be string, tuple, or ExceptionChainRepr
        error_msg = str(report.longrepr)[:500]

    # Check if the test item stored perf_stats in its stash or func args
    perf_stats = None
    if hasattr(report, "user_properties"):
        for name, value in report.user_properties:
            if name == "perf_stats":
                perf_stats = value
                break

    result = TestResult(
        node_id=report.nodeid,
        name=report.location[-1] if report.location else report.nodeid,
        tier=_classify_tier(report.nodeid),
        status=status,
        duration_s=report.duration,
        markers=[],  # markers not available in report, filled from item
        error_message=error_msg,
        perf_stats=perf_stats,
    )
    _collector.add(result)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call):
    """Hook wrapper to capture markers and perf_stats from the test item."""
    outcome = yield
    report = outcome.get_result()
    if report.when == "call":
        # Attach markers to the matching collected result
        for r in _collector.results:
            if r.node_id == item.nodeid and not r.markers:
                r.markers = _get_markers(item)
                break

        # Attach perf_stats from item stash into the report
        perf_stats = item.stash.get("perf_stats", None)
        if perf_stats:
            # Ensure JSON-serializable: call .to_dict() if available
            if hasattr(perf_stats, "to_dict"):
                perf_stats = perf_stats.to_dict()
            elif isinstance(perf_stats, dict):
                perf_stats = _sanitize_dict(perf_stats)
            report.user_properties.append(("perf_stats", perf_stats))
            for r in _collector.results:
                if r.node_id == item.nodeid:
                    r.perf_stats = perf_stats
                    break


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    _collector.session_end = time.monotonic()

    report_path = session.config.getoption("--report-json", default="reports/ts1_report.json")
    md_path = session.config.getoption("--report-md", default="")

    report_data = _collector.to_report()

    # Write JSON report
    rp = Path(report_path)
    rp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text(json.dumps(report_data, ensure_ascii=False, indent=2), encoding="utf-8")

    # Write timestamped copy
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    stamped = rp.parent / f"ts1_report_{ts}.json"
    stamped.write_text(json.dumps(report_data, ensure_ascii=False, indent=2), encoding="utf-8")

    # Optionally write MD report
    if md_path:
        md = _render_markdown(report_data)
        mp = Path(md_path)
        mp.parent.mkdir(parents=True, exist_ok=True)
        mp.write_text(md, encoding="utf-8")
        stamped_md = mp.parent / f"ts1_report_{ts}.md"
        stamped_md.write_text(md, encoding="utf-8")

    # Print summary to terminal
    summary = report_data["summary"]
    print(f"\n{'=' * 60}")
    print(f"TS1 Test Report: {rp}")
    print(
        f"  Total: {summary['total']}  "
        f"Passed: {summary['by_status']['passed']}  "
        f"Failed: {summary['by_status']['failed']}  "
        f"Skipped: {summary['by_status']['skipped']}"
    )
    print(f"  Pass rate: {summary['pass_rate']:.1%}")
    print(f"  Duration: {summary['session_duration_s']:.1f}s")
    for tier, counts in summary["by_tier"].items():
        print(
            f"  [{tier}] {counts['total']} tests, "
            f"{counts['passed']} passed, {counts['failed']} failed"
        )
    print(f"{'=' * 60}\n")


def _render_markdown(report: Dict[str, Any]) -> str:
    """Render the report dict into a readable Markdown string."""
    lines: List[str] = []
    lines.append(f"# TS1 Test Report")
    lines.append("")
    lines.append(f"**Generated**: {report['timestamp']}")
    lines.append(f"**Python**: {report['environment']['python_version']}")
    lines.append(f"**Platform**: {report['environment']['platform']}")
    lines.append("")

    # Summary table
    summary = report["summary"]
    lines.append("## Summary")
    lines.append("")
    lines.append(f"| Metric | Value |")
    lines.append(f"|--------|------:|")
    lines.append(f"| Total Tests | {summary['total']} |")
    lines.append(f"| Passed | {summary['by_status']['passed']} |")
    lines.append(f"| Failed | {summary['by_status']['failed']} |")
    lines.append(f"| Skipped | {summary['by_status']['skipped']} |")
    lines.append(f"| Pass Rate | {summary['pass_rate']:.1%} |")
    lines.append(f"| Duration | {summary['session_duration_s']:.1f}s |")
    lines.append("")

    # By tier
    lines.append("## Results by Tier")
    lines.append("")
    lines.append("| Tier | Total | Passed | Failed | Skipped | Pass Rate |")
    lines.append("|------|------:|-------:|-------:|--------:|----------:|")
    for tier in ["unit", "integration", "e2e", "performance", "security"]:
        counts = summary["by_tier"].get(tier, {"total": 0, "passed": 0, "failed": 0, "skipped": 0})
        rate = counts["passed"] / counts["total"] if counts["total"] else 0
        lines.append(
            f"| {tier} | {counts['total']} | {counts['passed']} | "
            f"{counts['failed']} | {counts['skipped']} | {rate:.1%} |"
        )
    lines.append("")

    # Failed tests detail
    failed = [t for t in report["tests"] if t["status"] == "failed"]
    if failed:
        lines.append("## Failed Tests")
        lines.append("")
        for t in failed:
            lines.append(f"### {t['name']}")
            lines.append(f"- **Tier**: {t['tier']}")
            lines.append(f"- **Node**: `{t['node_id']}`")
            lines.append(f"- **Duration**: {t['duration_s']:.2f}s")
            if t["error_message"]:
                lines.append(f"- **Error**:")
                lines.append("```")
                lines.append(t["error_message"][:500])
                lines.append("```")
            lines.append("")

    # Performance summary
    perf = report.get("performance_summary", {})
    if perf and perf.get("endpoints"):
        lines.append("## Performance Metrics")
        lines.append("")
        lines.append("| Endpoint | Samples | P50 | P95 | P99 | Mean | Max | Success Rate |")
        lines.append("|----------|--------:|----:|----:|----:|-----:|----:|------------:|")
        for ep in perf["endpoints"]:
            lines.append(
                f"| {ep.get('label', 'N/A')} | {ep.get('count', 0)} | "
                f"{ep.get('p50_ms', 0):.1f}ms | {ep.get('p95_ms', 0):.1f}ms | "
                f"{ep.get('p99_ms', 0):.1f}ms | {ep.get('mean_ms', 0):.1f}ms | "
                f"{ep.get('max_ms', 0):.1f}ms | {ep.get('success_rate', 0):.1%} |"
            )
        lines.append("")

    # All tests list
    lines.append("## All Tests")
    lines.append("")
    lines.append("| # | Name | Tier | Status | Duration |")
    lines.append("|--:|------|------|--------|---------:|")
    for i, t in enumerate(report["tests"], 1):
        status_icon = {"passed": "PASS", "failed": "FAIL", "skipped": "SKIP", "error": "ERR"}.get(
            t["status"], "?"
        )
        lines.append(
            f"| {i} | {t['name'][:60]} | {t['tier']} | {status_icon} | {t['duration_s']:.3f}s |"
        )
    lines.append("")

    return "\n".join(lines)
