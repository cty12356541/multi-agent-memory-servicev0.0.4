"""
请求指标收集

跟踪请求性能、成功率和延迟分布
"""

import threading
import time
from collections import deque
from typing import Any, Deque, Dict, List, Optional


class RequestMetrics:
    """请求指标收集器（线程安全）"""

    def __init__(self, max_history: int = 10000):
        self._lock = threading.Lock()
        self._history: Deque[Dict[str, Any]] = deque(maxlen=max_history)
        self._total = 0
        self._errors = 0

    def record_request(
        self,
        request_id: str,
        request_type: str,
        route: str,
        latency_ms: float,
        success: bool,
        error_type: Optional[str] = None,
        namespace: Optional[str] = None,
        agent_id: Optional[str] = None,
    ) -> None:
        """记录一次请求"""
        record = {
            "request_id": request_id,
            "request_type": request_type,
            "route": route,
            "latency_ms": latency_ms,
            "success": success,
            "error_type": error_type,
            "namespace": namespace,
            "agent_id": agent_id,
            "timestamp": time.time(),
        }
        with self._lock:
            self._history.append(record)
            self._total += 1
            if not success:
                self._errors += 1

    def get_total_requests(self) -> int:
        with self._lock:
            return self._total

    def get_success_rate(self) -> float:
        with self._lock:
            if self._total == 0:
                return 1.0
            return (self._total - self._errors) / self._total

    def get_error_count(self) -> int:
        with self._lock:
            return self._errors

    def get_average_latency(self) -> float:
        with self._lock:
            if not self._history:
                return 0.0
            latencies = [r["latency_ms"] for r in self._history if "latency_ms" in r]
            return sum(latencies) / len(latencies) if latencies else 0.0

    def get_p50_latency(self) -> float:
        return self._percentile(50)

    def get_p95_latency(self) -> float:
        return self._percentile(95)

    def _percentile(self, pct: float) -> float:
        with self._lock:
            if not self._history:
                return 0.0
            latencies = sorted(r["latency_ms"] for r in self._history if "latency_ms" in r)
            if not latencies:
                return 0.0
            idx = int(len(latencies) * pct / 100)
            idx = min(idx, len(latencies) - 1)
            return latencies[idx]

    def get_requests_by_type(self) -> Dict[str, int]:
        with self._lock:
            counts: Dict[str, int] = {}
            for r in self._history:
                rt = r.get("request_type", "unknown")
                counts[rt] = counts.get(rt, 0) + 1
            return counts

    def get_requests_by_route(self) -> Dict[str, int]:
        with self._lock:
            counts: Dict[str, int] = {}
            for r in self._history:
                route = r.get("route", "unknown")
                counts[route] = counts.get(route, 0) + 1
            return counts

    def get_recent_errors(self, limit: int = 10) -> List[Dict[str, Any]]:
        with self._lock:
            errors = [
                {
                    "request_id": r.get("request_id", ""),
                    "error_type": r.get("error_type", ""),
                    "latency_ms": r.get("latency_ms", 0),
                }
                for r in reversed(self._history)
                if not r.get("success", True)
            ]
            return errors[:limit]

    def get_time_window_records(self, window_seconds: float = 3600) -> List[Dict[str, Any]]:
        """获取时间窗口内的记录"""
        cutoff = time.time() - window_seconds
        with self._lock:
            return [r for r in self._history if r.get("timestamp", 0) >= cutoff]
