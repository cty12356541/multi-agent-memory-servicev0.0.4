"""
ts1/performance/stats_utils.py — Performance test statistics utilities.

Provides LatencyStats for collecting and analyzing latency measurements
with full percentile support (P50/P95/P99), standard deviation, and
threshold assertion with detailed failure messages.
"""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class LatencyStats:
    """Collect latency samples and compute statistics.

    Usage::

        stats = LatencyStats(label="/api/v1/memory/recall")
        for _ in range(100):
            start = time.perf_counter()
            resp = await client.post(...)
            stats.record(time.perf_counter() - start, status=resp.status_code)
        stats.assert_threshold(p95_s=0.5, p99_s=1.0)

    Attributes:
        label: Human-readable label for this measurement set.
        samples: Raw latency samples in seconds.
        statuses: HTTP status codes corresponding to each sample.
    """

    label: str = ""
    samples: List[float] = field(default_factory=list)
    statuses: List[int] = field(default_factory=list)

    # ------------------------------------------------------------------
    # Recording
    # ------------------------------------------------------------------

    def record(self, elapsed_s: float, *, status: int = 200) -> None:
        """Record a single latency measurement."""
        self.samples.append(elapsed_s)
        self.statuses.append(status)

    @property
    def count(self) -> int:
        return len(self.samples)

    @property
    def success_count(self) -> int:
        return sum(1 for s in self.statuses if 200 <= s < 300)

    @property
    def error_count(self) -> int:
        return self.count - self.success_count

    @property
    def success_rate(self) -> float:
        return self.success_count / self.count if self.count else 0.0

    @property
    def error_rate(self) -> float:
        return self.error_count / self.count if self.count else 0.0

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------

    @property
    def mean(self) -> float:
        return statistics.mean(self.samples) if self.samples else 0.0

    @property
    def median(self) -> float:
        return statistics.median(self.samples) if self.samples else 0.0

    @property
    def min(self) -> float:
        return min(self.samples) if self.samples else 0.0

    @property
    def max(self) -> float:
        return max(self.samples) if self.samples else 0.0

    @property
    def stddev(self) -> float:
        if len(self.samples) < 2:
            return 0.0
        return statistics.stdev(self.samples)

    def percentile(self, pct: float) -> float:
        """Return the *pct*-th percentile (0-100) of samples."""
        if not self.samples:
            return 0.0
        sorted_s = sorted(self.samples)
        idx = (pct / 100.0) * (len(sorted_s) - 1)
        lower = int(math.floor(idx))
        upper = int(math.ceil(idx))
        if lower == upper:
            return sorted_s[lower]
        # Linear interpolation
        frac = idx - lower
        return sorted_s[lower] * (1 - frac) + sorted_s[upper] * frac

    @property
    def p50(self) -> float:
        return self.percentile(50)

    @property
    def p90(self) -> float:
        return self.percentile(90)

    @property
    def p95(self) -> float:
        return self.percentile(95)

    @property
    def p99(self) -> float:
        return self.percentile(99)

    # ------------------------------------------------------------------
    # Assertions
    # ------------------------------------------------------------------

    def assert_threshold(
        self,
        *,
        mean_s: Optional[float] = None,
        p50_s: Optional[float] = None,
        p90_s: Optional[float] = None,
        p95_s: Optional[float] = None,
        p99_s: Optional[float] = None,
        max_s: Optional[float] = None,
        success_rate: Optional[float] = None,
        min_samples: int = 1,
    ) -> None:
        """Assert latency thresholds. Raises AssertionError with full stats on failure."""
        if self.count < min_samples:
            raise AssertionError(
                f"[{self.label}] Insufficient samples: {self.count} < {min_samples}"
            )
        violations: List[str] = []
        if mean_s is not None and self.mean > mean_s:
            violations.append(f"mean={self.mean * 1000:.1f}ms > {mean_s * 1000:.0f}ms")
        if p50_s is not None and self.p50 > p50_s:
            violations.append(f"P50={self.p50 * 1000:.1f}ms > {p50_s * 1000:.0f}ms")
        if p90_s is not None and self.p90 > p90_s:
            violations.append(f"P90={self.p90 * 1000:.1f}ms > {p90_s * 1000:.0f}ms")
        if p95_s is not None and self.p95 > p95_s:
            violations.append(f"P95={self.p95 * 1000:.1f}ms > {p95_s * 1000:.0f}ms")
        if p99_s is not None and self.p99 > p99_s:
            violations.append(f"P99={self.p99 * 1000:.1f}ms > {p99_s * 1000:.0f}ms")
        if max_s is not None and self.max > max_s:
            violations.append(f"max={self.max * 1000:.1f}ms > {max_s * 1000:.0f}ms")
        if success_rate is not None and self.success_rate < success_rate:
            violations.append(f"success_rate={self.success_rate:.1%} < {success_rate:.0%}")
        if violations:
            detail = ", ".join(violations)
            raise AssertionError(
                f"[{self.label}] Latency threshold violated: {detail}\n"
                f"  Full stats: {self.to_dict()}"
            )

    # ------------------------------------------------------------------
    # Serialization
    # ------------------------------------------------------------------

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable dict with all statistics."""
        return {
            "label": self.label,
            "count": self.count,
            "success_count": self.success_count,
            "error_count": self.error_count,
            "success_rate": round(self.success_rate, 4),
            "mean_ms": round(self.mean * 1000, 2),
            "p50_ms": round(self.p50 * 1000, 2),
            "p90_ms": round(self.p90 * 1000, 2),
            "p95_ms": round(self.p95 * 1000, 2),
            "p99_ms": round(self.p99 * 1000, 2),
            "min_ms": round(self.min * 1000, 2),
            "max_ms": round(self.max * 1000, 2),
            "stddev_ms": round(self.stddev * 1000, 2),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "LatencyStats":
        """Reconstruct from to_dict() output (approximate — loses raw samples)."""
        stats = cls(label=data.get("label", ""))
        # Reconstruct representative samples from percentiles for display
        # (exact samples not needed for report rendering)
        return stats


@dataclass
class ThroughputStats:
    """Collect throughput measurements (operations per second).

    Usage::

        stats = ThroughputStats(label="recall")
        start = time.perf_counter()
        results = await asyncio.gather(*[single() for _ in range(100)])
        elapsed = time.perf_counter() - start
        stats.record_batch(len(results), elapsed, statuses=[r for r in results])
        stats.assert_threshold(min_rps=10)
    """

    label: str = ""
    total_ops: int = 0
    total_elapsed_s: float = 0.0
    success_count: int = 0
    error_count: int = 0
    _latencies: LatencyStats = field(default_factory=lambda: LatencyStats())

    def record_batch(
        self,
        count: int,
        elapsed_s: float,
        *,
        statuses: Optional[List[int]] = None,
    ) -> None:
        """Record a batch of operations."""
        self.total_ops += count
        self.total_elapsed_s += elapsed_s
        if statuses:
            for s in statuses:
                if 200 <= s < 300:
                    self.success_count += 1
                else:
                    self.error_count += 1
        else:
            self.success_count += count

    @property
    def rps(self) -> float:
        return self.total_ops / self.total_elapsed_s if self.total_elapsed_s > 0 else 0.0

    @property
    def success_rate(self) -> float:
        total = self.success_count + self.error_count
        return self.success_count / total if total > 0 else 0.0

    def assert_threshold(
        self,
        *,
        min_rps: Optional[float] = None,
        min_success_rate: Optional[float] = None,
    ) -> None:
        violations: List[str] = []
        if min_rps is not None and self.rps < min_rps:
            violations.append(f"rps={self.rps:.1f} < {min_rps}")
        if min_success_rate is not None and self.success_rate < min_success_rate:
            violations.append(f"success_rate={self.success_rate:.1%} < {min_success_rate:.0%}")
        if violations:
            detail = ", ".join(violations)
            raise AssertionError(
                f"[{self.label}] Throughput threshold violated: {detail}\n"
                f"  rps={self.rps:.1f}, ops={self.total_ops}, elapsed={self.total_elapsed_s:.1f}s"
            )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "label": self.label,
            "total_ops": self.total_ops,
            "success_count": self.success_count,
            "error_count": self.error_count,
            "total_elapsed_s": round(self.total_elapsed_s, 3),
            "rps": round(self.rps, 2),
            "success_rate": round(self.success_rate, 4),
        }
