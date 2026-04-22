#!/usr/bin/env python3
"""
scripts/benchmarks/generate_comprehensive_report.py

Unified report generator that reads JSON reports from multiple sources
(ts1 pytest, locust, iterative benchmarks) and produces a single
comprehensive Markdown report.

Usage:
    # Generate from ts1 report only
    python scripts/benchmarks/generate_comprehensive_report.py \
        --ts1 reports/ts1_report.json

    # Generate from all sources
    python scripts/benchmarks/generate_comprehensive_report.py \
        --ts1 reports/ts1_report.json \
        --locust reports/locust/locust_report_latest.json \
        --iterative reports/iterative/iterative_benchmark_latest.json \
        --output reports/comprehensive_report.md

    # Generate with historical comparison
    python scripts/benchmarks/generate_comprehensive_report.py \
        --ts1 reports/ts1_report.json \
        --history-dir reports/history/ \
        --output reports/comprehensive_report.md
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


# ---------------------------------------------------------------------------
# Data loaders
# ---------------------------------------------------------------------------


def load_json(path: Path) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as e:
        print(f"[WARN] Failed to load {path}: {e}", file=sys.stderr)
        return None


# ---------------------------------------------------------------------------
# Markdown rendering
# ---------------------------------------------------------------------------


class ComprehensiveReport:
    """Render a comprehensive test report from multiple data sources."""

    def __init__(
        self,
        ts1_data: Optional[Dict] = None,
        locust_data: Optional[Dict] = None,
        iterative_data: Optional[Dict] = None,
        history_dir: Optional[Path] = None,
    ):
        self.ts1 = ts1_data
        self.locust = locust_data
        self.iterative = iterative_data
        self.history_dir = history_dir

    def render(self) -> str:
        lines: List[str] = []
        lines.append("# Multi-Agent Memory Service — Test Report")
        lines.append("")
        lines.append(
            f"**Generated**: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}"
        )
        lines.append("")

        # Executive summary
        lines.extend(self._executive_summary())
        lines.append("")

        # TS1 test results
        if self.ts1:
            lines.extend(self._ts1_section())

        # Performance metrics from ts1
        if self.ts1 and self.ts1.get("performance_summary", {}).get("endpoints"):
            lines.extend(self._ts1_perf_section())

        # Locust results
        if self.locust:
            lines.extend(self._locust_section())

        # Iterative benchmark
        if self.iterative:
            lines.extend(self._iterative_section())

        # Historical comparison
        if self.history_dir:
            lines.extend(self._history_section())

        # Recommendations
        lines.extend(self._recommendations())
        lines.append("")

        return "\n".join(lines)

    # ----- Executive Summary -----

    def _executive_summary(self) -> List[str]:
        lines = [
            "---",
            "",
            "## Executive Summary",
            "",
        ]

        # Overall health
        ts1_summary = self.ts1.get("summary", {}) if self.ts1 else {}
        total = ts1_summary.get("total", 0)
        passed = ts1_summary.get("by_status", {}).get("passed", 0)
        failed = ts1_summary.get("by_status", {}).get("failed", 0)
        skipped = ts1_summary.get("by_status", {}).get("skipped", 0)
        pass_rate = ts1_summary.get("pass_rate", 0)
        duration = ts1_summary.get("session_duration_s", 0)

        lines.append("| Metric | Value | Status |")
        lines.append("|--------|------:|:------:|")

        # Pass rate assessment
        rate_status = "PASS" if pass_rate >= 0.95 else ("WARN" if pass_rate >= 0.80 else "FAIL")
        lines.append(f"| Test Pass Rate | {pass_rate:.1%} | {rate_status} |")
        lines.append(f"| Total Tests | {total} | |")
        lines.append(f"| Passed / Failed / Skipped | {passed} / {failed} / {skipped} | |")
        lines.append(f"| Test Duration | {duration:.1f}s | |")

        # Performance health
        perf = (self.ts1 or {}).get("performance_summary", {})
        if perf and perf.get("endpoints"):
            all_p95 = [ep.get("p95_ms", 0) for ep in perf["endpoints"] if ep.get("p95_ms")]
            if all_p95:
                worst_p95 = max(all_p95)
                p95_status = "PASS" if worst_p95 < 500 else ("WARN" if worst_p95 < 2000 else "FAIL")
                lines.append(f"| Worst P95 Latency | {worst_p95:.1f}ms | {p95_status} |")

        # Locust health
        if self.locust:
            loc_err = self.locust.get("failure_rate", 0)
            loc_rps = self.locust.get("total_rps", 0)
            err_status = "PASS" if loc_err < 0.05 else ("WARN" if loc_err < 0.15 else "FAIL")
            lines.append(f"| Load Test Error Rate | {loc_err:.1%} | {err_status} |")
            lines.append(f"| Load Test RPS | {loc_rps:.1f} | |")

        lines.append("")

        # Quick verdict
        if pass_rate >= 0.95 and (not self.locust or self.locust.get("failure_rate", 0) < 0.05):
            lines.append("> **Verdict: PASS** — All critical metrics within thresholds.")
        elif pass_rate >= 0.80:
            lines.append(
                "> **Verdict: WARNING** — Some metrics below threshold. Review details below."
            )
        else:
            lines.append("> **Verdict: FAIL** — Critical metrics below minimum thresholds.")
        lines.append("")
        lines.append("---")
        lines.append("")
        return lines

    # ----- TS1 Test Results -----

    def _ts1_section(self) -> List[str]:
        lines = [
            "## Functional Test Results (ts1)",
            "",
        ]

        summary = self.ts1.get("summary", {})
        by_tier = summary.get("by_tier", {})

        # Tier summary table
        lines.append("### Results by Tier")
        lines.append("")
        lines.append("| Tier | Total | Passed | Failed | Skipped | Pass Rate |")
        lines.append("|------|------:|-------:|-------:|--------:|----------:|")
        for tier in ["unit", "integration", "e2e", "performance", "security"]:
            c = by_tier.get(tier, {"total": 0, "passed": 0, "failed": 0, "skipped": 0})
            rate = c["passed"] / c["total"] if c["total"] else 0
            lines.append(
                f"| {tier} | {c['total']} | {c['passed']} | {c['failed']} | {c['skipped']} | {rate:.1%} |"
            )
        lines.append("")

        # Failed tests
        failed = [t for t in self.ts1.get("tests", []) if t["status"] == "failed"]
        if failed:
            lines.append("### Failed Tests")
            lines.append("")
            for t in failed:
                lines.append(f"#### `{t['name']}`")
                lines.append(f"- **Tier**: {t['tier']}")
                lines.append(f"- **Duration**: {t['duration_s']:.3f}s")
                if t.get("error_message"):
                    lines.append(f"- **Error**:")
                    lines.append("```")
                    # Show last meaningful part of error
                    err = t["error_message"]
                    if len(err) > 300:
                        err = "..." + err[-300:]
                    lines.append(err)
                    lines.append("```")
                lines.append("")

        # Skipped tests
        skipped = [t for t in self.ts1.get("tests", []) if t["status"] == "skipped"]
        if skipped:
            lines.append(f"### Skipped Tests ({len(skipped)})")
            lines.append("")
            lines.append("| Test | Tier |")
            lines.append("|------|------|")
            for t in skipped:
                lines.append(f"| {t['name'][:70]} | {t['tier']} |")
            lines.append("")

        # Full test list (collapsible)
        all_tests = self.ts1.get("tests", [])
        lines.append("<details>")
        lines.append("<summary>All Test Cases (click to expand)</summary>")
        lines.append("")
        lines.append("| # | Name | Tier | Status | Duration |")
        lines.append("|--:|------|------|:------:|---------:|")
        for i, t in enumerate(all_tests, 1):
            icon = {"passed": "PASS", "failed": "FAIL", "skipped": "SKIP"}.get(t["status"], "?")
            lines.append(
                f"| {i} | {t['name'][:65]} | {t['tier']} | {icon} | {t['duration_s']:.3f}s |"
            )
        lines.append("")
        lines.append("</details>")
        lines.append("")
        return lines

    # ----- TS1 Performance Metrics -----

    def _ts1_perf_section(self) -> List[str]:
        perf = self.ts1.get("performance_summary", {})
        endpoints = perf.get("endpoints", [])
        if not endpoints:
            return []

        lines = [
            "---",
            "",
            "## Performance Metrics (ts1)",
            "",
            "### Latency Distribution by Endpoint",
            "",
            "| Endpoint | Samples | P50 | P95 | P99 | Mean | Max | StdDev | Success Rate |",
            "|----------|--------:|----:|----:|----:|-----:|----:|-------:|------------:|",
        ]
        for ep in sorted(endpoints, key=lambda x: x.get("p95_ms", 0), reverse=True):
            lines.append(
                f"| {ep.get('label', 'N/A')[:40]} | {ep.get('count', 0)} | "
                f"{ep.get('p50_ms', 0):.1f}ms | {ep.get('p95_ms', 0):.1f}ms | "
                f"{ep.get('p99_ms', 0):.1f}ms | {ep.get('mean_ms', 0):.1f}ms | "
                f"{ep.get('max_ms', 0):.1f}ms | {ep.get('stddev_ms', 0):.1f}ms | "
                f"{ep.get('success_rate', 0):.1%} |"
            )
        lines.append("")

        # Latency tier assessment
        lines.append("### Latency Assessment")
        lines.append("")
        lines.append("| Category | Threshold | Endpoints Meeting | Status |")
        lines.append("|----------|-----------|------------------:|:------:|")
        # Fast endpoints (< 100ms P95)
        fast = [e for e in endpoints if e.get("p95_ms", 999) < 100]
        medium = [e for e in endpoints if 100 <= e.get("p95_ms", 999) < 500]
        slow = [e for e in endpoints if e.get("p95_ms", 999) >= 500]
        lines.append(
            f"| Fast (P95 < 100ms) | {len(fast)}/{len(endpoints)} | {'PASS' if len(slow) == 0 else 'WARN'} |"
        )
        lines.append(f"| Medium (100ms ≤ P95 < 500ms) | {len(medium)}/{len(endpoints)} | |")
        lines.append(
            f"| Slow (P95 ≥ 500ms) | {len(slow)}/{len(endpoints)} | {'FAIL' if len(slow) > 0 else 'PASS'} |"
        )
        if slow:
            for s in slow:
                lines.append(f"   - **Slow**: {s.get('label')} P95={s.get('p95_ms', 0):.1f}ms")
        lines.append("")
        return lines

    # ----- Locust Section -----

    def _locust_section(self) -> List[str]:
        lines = [
            "---",
            "",
            "## Load Test Results (Locust)",
            "",
        ]
        lines.append("| Metric | Value |")
        lines.append("|--------|------:|")
        lines.append(f"| Total Requests | {self.locust.get('total_requests', 0):,} |")
        lines.append(f"| Total Failures | {self.locust.get('total_failures', 0):,} |")
        lines.append(f"| Failure Rate | {self.locust.get('failure_rate', 0):.2%} |")
        lines.append(f"| Requests/sec | {self.locust.get('total_rps', 0):.1f} |")
        lines.append(f"| Average Response Time | {self.locust.get('avg_response_time', 0):.1f}ms |")
        lines.append(f"| P50 Response Time | {self.locust.get('p50_response_time', 0):.1f}ms |")
        lines.append(f"| P95 Response Time | {self.locust.get('p95_response_time', 0):.1f}ms |")
        lines.append(f"| P99 Response Time | {self.locust.get('p99_response_time', 0):.1f}ms |")
        lines.append(f"| Max Response Time | {self.locust.get('max_response_time', 0):.1f}ms |")
        lines.append("")

        # Per-endpoint
        by_ep = self.locust.get("by_endpoint", {})
        if by_ep:
            lines.append("### Per-Endpoint Breakdown")
            lines.append("")
            lines.append(
                "| Endpoint | Requests | Failures | Avg (ms) | P95 (ms) | P99 (ms) | Error Rate |"
            )
            lines.append(
                "|----------|---------:|---------:|---------:|---------:|---------:|----------:|"
            )
            for name, ep in sorted(by_ep.items()):
                err_rate = (
                    ep.get("failures", 0) / ep.get("requests", 1) if ep.get("requests") else 0
                )
                lines.append(
                    f"| {name[:50]} | {ep.get('requests', 0):,} | {ep.get('failures', 0):,} | "
                    f"{ep.get('avg_ms', 0):.1f} | {ep.get('p95_ms', 0):.1f} | "
                    f"{ep.get('p99_ms', 0):.1f} | {err_rate:.2%} |"
                )
            lines.append("")
        return lines

    # ----- Iterative Benchmark Section -----

    def _iterative_section(self) -> List[str]:
        lines = [
            "---",
            "",
            "## Iterative Benchmark Results",
            "",
        ]
        lines.append(f"**Run ID**: `{self.iterative.get('run_id', 'N/A')}`")
        lines.append(f"**Timestamp**: {self.iterative.get('timestamp', 'N/A')}")
        lines.append("")

        # CRUD stats
        total_ops = self.iterative.get("total_crud_ops", 0)
        ok_ops = self.iterative.get("http_200_ops", 0)
        crud_rate = ok_ops / total_ops if total_ops else 0

        lines.append("### CRUD Operations")
        lines.append("")
        lines.append("| Metric | Value |")
        lines.append("|--------|------:|")
        lines.append(f"| Total Operations | {total_ops} |")
        lines.append(f"| Successful (HTTP 200) | {ok_ops} |")
        lines.append(f"| CRUD Pass Rate | {crud_rate:.1%} |")
        lines.append("")

        op_ok = self.iterative.get("op_ok_counts", {})
        latency_by_op = self.iterative.get("latency_ms_by_op", {})
        if op_ok:
            lines.append("| Operation | Successes | Avg Latency |")
            lines.append("|-----------|----------:|------------:|")
            for op in ["create", "read", "update", "delete"]:
                ok = op_ok.get(op, 0)
                lat = latency_by_op.get(op, {}).get("avg_ms", 0)
                lines.append(f"| {op} | {ok} | {lat:.1f}ms |")
            lines.append("")

        # Recall stats
        recall_total = self.iterative.get("recall_total", 0)
        recall_passed = self.iterative.get("recall_passed", 0)
        if recall_total > 0:
            lines.append("### Recall Quality")
            lines.append("")
            lines.append(f"| Total Recall Tests | {recall_total} |")
            lines.append(f"| Passed | {recall_passed} |")
            lines.append(f"| Recall Pass Rate | {recall_passed / recall_total:.1%} |")
            lines.append("")

            # Show failed recalls
            recall_results = self.iterative.get("recall_results", [])
            failed_recalls = [r for r in recall_results if not r.get("passed")]
            if failed_recalls:
                lines.append("**Failed Recalls**:")
                lines.append("")
                for r in failed_recalls[:10]:
                    lines.append(
                        f"- `{r.get('case_id', '?')}` ({r.get('shape', '?')}): "
                        f"found {r.get('found_terms', [])}, "
                        f"missing {[t for t in r.get('expected_terms', []) if t not in r.get('found_terms', [])]}"
                    )
                lines.append("")
        return lines

    # ----- Historical Comparison -----

    def _history_section(self) -> List[str]:
        if not self.history_dir or not self.history_dir.exists():
            return []

        reports = sorted(self.history_dir.glob("ts1_report_*.json"))
        if len(reports) < 2:
            return []

        lines = [
            "---",
            "",
            "## Historical Comparison",
            "",
        ]

        # Load last N reports
        recent = reports[-5:]
        lines.append("| Date | Total | Passed | Failed | Pass Rate | Duration |")
        lines.append("|------|------:|-------:|-------:|----------:|---------:|")

        for rp in recent:
            data = load_json(rp)
            if not data:
                continue
            s = data.get("summary", {})
            ts = data.get("timestamp", rp.stem)
            # Try to parse timestamp
            try:
                dt = datetime.fromisoformat(ts)
                date_str = dt.strftime("%m-%d %H:%M")
            except (ValueError, TypeError):
                date_str = ts[:16]
            lines.append(
                f"| {date_str} | {s.get('total', 0)} | "
                f"{s.get('by_status', {}).get('passed', 0)} | "
                f"{s.get('by_status', {}).get('failed', 0)} | "
                f"{s.get('pass_rate', 0):.1%} | "
                f"{s.get('session_duration_s', 0):.1f}s |"
            )
        lines.append("")

        # Performance trend
        all_perf = []
        for rp in recent:
            data = load_json(rp)
            if data and data.get("performance_summary", {}).get("endpoints"):
                all_perf.append(
                    {
                        "timestamp": data.get("timestamp", ""),
                        "endpoints": data["performance_summary"]["endpoints"],
                    }
                )

        if len(all_perf) >= 2:
            lines.append("### Performance Trend")
            lines.append("")
            lines.append("| Date | Endpoints Tested | Worst P95 | Avg P95 |")
            lines.append("|------|----------------:|----------:|--------:|")
            for p in all_perf:
                eps = p["endpoints"]
                p95s = [e.get("p95_ms", 0) for e in eps if e.get("p95_ms")]
                ts = p["timestamp"][:16]
                if p95s:
                    lines.append(
                        f"| {ts} | {len(eps)} | {max(p95s):.1f}ms | {sum(p95s) / len(p95s):.1f}ms |"
                    )
                else:
                    lines.append(f"| {ts} | {len(eps)} | N/A | N/A |")
            lines.append("")

        return lines

    # ----- Recommendations -----

    def _recommendations(self) -> List[str]:
        lines = [
            "---",
            "",
            "## Automated Recommendations",
            "",
        ]

        recs: List[Dict[str, str]] = []

        # Check pass rate
        ts1_summary = (self.ts1 or {}).get("summary", {})
        pass_rate = ts1_summary.get("pass_rate", 1.0)
        if pass_rate < 0.80:
            recs.append(
                {
                    "priority": "HIGH",
                    "area": "Stability",
                    "finding": f"Pass rate is {pass_rate:.1%} — below 80% threshold",
                    "action": "Fix failing tests before release. See Failed Tests section above.",
                }
            )
        elif pass_rate < 0.95:
            recs.append(
                {
                    "priority": "MEDIUM",
                    "area": "Stability",
                    "finding": f"Pass rate is {pass_rate:.1%} — below 95% target",
                    "action": "Review skipped and failed tests. Address known issues.",
                }
            )

        # Check performance
        perf = (self.ts1 or {}).get("performance_summary", {})
        if perf and perf.get("endpoints"):
            slow = [e for e in perf["endpoints"] if e.get("p95_ms", 0) > 1000]
            if slow:
                names = ", ".join(e.get("label", "?") for e in slow)
                recs.append(
                    {
                        "priority": "HIGH",
                        "area": "Performance",
                        "finding": f"{len(slow)} endpoint(s) with P95 > 1000ms: {names}",
                        "action": "Investigate slow endpoints. Check DB queries, external API calls, and caching.",
                    }
                )

            high_error = [e for e in perf["endpoints"] if e.get("error_rate", 0) > 0.1]
            if high_error:
                names = ", ".join(e.get("label", "?") for e in high_error)
                recs.append(
                    {
                        "priority": "HIGH",
                        "area": "Reliability",
                        "finding": f"{len(high_error)} endpoint(s) with error rate > 10%: {names}",
                        "action": "These endpoints are unreliable under load. Check error logs.",
                    }
                )

        # Check load test results
        if self.locust:
            loc_err = self.locust.get("failure_rate", 0)
            if loc_err > 0.05:
                recs.append(
                    {
                        "priority": "HIGH",
                        "area": "Load",
                        "finding": f"Load test failure rate: {loc_err:.1%}",
                        "action": "Investigate failures under load. Check connection limits and timeouts.",
                    }
                )

        # Check iterative benchmark
        if self.iterative:
            total = self.iterative.get("total_crud_ops", 0)
            ok = self.iterative.get("http_200_ops", 0)
            if total and ok / total < 0.5:
                recs.append(
                    {
                        "priority": "HIGH",
                        "area": "CRUD",
                        "finding": f"CRUD pass rate: {ok / total:.1%} — less than half succeeded",
                        "action": "Check WriteRouter and store connectivity. See FINDINGS.md for known issues.",
                    }
                )

        if recs:
            lines.append("| # | Priority | Area | Finding | Action |")
            lines.append("|--:|:--------:|------|---------|--------|")
            for i, r in enumerate(recs, 1):
                lines.append(
                    f"| {i} | {r['priority']} | {r['area']} | {r['finding']} | {r['action']} |"
                )
        else:
            lines.append("No issues found. All metrics within acceptable thresholds.")
        lines.append("")
        return lines


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate comprehensive test report")
    parser.add_argument("--ts1", type=Path, help="Path to ts1 JSON report")
    parser.add_argument("--locust", type=Path, help="Path to Locust JSON report")
    parser.add_argument("--iterative", type=Path, help="Path to iterative benchmark JSON report")
    parser.add_argument(
        "--history-dir", type=Path, help="Directory with historical reports for comparison"
    )
    parser.add_argument(
        "--output",
        "-o",
        type=Path,
        default=Path("reports/comprehensive_report.md"),
        help="Output Markdown path",
    )
    args = parser.parse_args()

    ts1_data = load_json(args.ts1) if args.ts1 else None
    locust_data = load_json(args.locust) if args.locust else None
    iterative_data = load_json(args.iterative) if args.iterative else None

    reporter = ComprehensiveReport(
        ts1_data=ts1_data,
        locust_data=locust_data,
        iterative_data=iterative_data,
        history_dir=args.history_dir,
    )

    md = reporter.render()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(md, encoding="utf-8")

    # Also write timestamped copy
    ts = time.strftime("%Y%m%d_%H%M%S")
    stamped = args.output.parent / f"comprehensive_report_{ts}.md"
    stamped.write_text(md, encoding="utf-8")

    print(f"Report written to: {args.output}")
    print(f"Timestamped copy:  {stamped}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
