"""
综合指标收集器

组合请求指标和召回指标，提供全局指标视图
"""

import threading
from typing import Any, Dict, Optional

from memory_service.metrics.request_metrics import RequestMetrics
from memory_service.metrics.recall_metrics import RecallMetrics


class MetricsCollector:
    """综合指标收集器（线程安全单例）"""

    def __init__(self):
        self._lock = threading.Lock()
        self._request_metrics = RequestMetrics()
        self._recall_metrics = RecallMetrics()
        self._llm_call_count = 0
        self._llm_total_tokens = 0
        self._llm_total_latency_ms = 0.0
        self._active_connections = 0
        self._memory_usage_bytes: Optional[int] = None

    @property
    def request_metrics(self) -> RequestMetrics:
        return self._request_metrics

    @property
    def recall_metrics(self) -> RecallMetrics:
        return self._recall_metrics

    def record_llm_call(self, prompt_tokens: int, completion_tokens: int, latency_ms: float) -> None:
        """记录 LLM 调用"""
        with self._lock:
            self._llm_call_count += 1
            self._llm_total_tokens += prompt_tokens + completion_tokens
            self._llm_total_latency_ms += latency_ms

    def increment_connections(self) -> None:
        with self._lock:
            self._active_connections += 1

    def decrement_connections(self) -> None:
        with self._lock:
            self._active_connections = max(0, self._active_connections - 1)

    def set_memory_usage(self, bytes_used: int) -> None:
        with self._lock:
            self._memory_usage_bytes = bytes_used

    def get_summary(self) -> Dict[str, Any]:
        """获取综合指标摘要"""
        with self._lock:
            avg_llm_tokens = (
                self._llm_total_tokens / self._llm_call_count
                if self._llm_call_count > 0
                else 0
            )
            avg_llm_latency = (
                self._llm_total_latency_ms / self._llm_call_count
                if self._llm_call_count > 0
                else 0.0
            )

            return {
                "requests": {
                    "total": self._request_metrics.get_total_requests(),
                    "success_rate": round(self._request_metrics.get_success_rate(), 3),
                    "error_count": self._request_metrics.get_error_count(),
                    "avg_latency_ms": round(self._request_metrics.get_average_latency(), 2),
                    "p50_latency_ms": round(self._request_metrics.get_p50_latency(), 2),
                    "p95_latency_ms": round(self._request_metrics.get_p95_latency(), 2),
                    "by_type": self._request_metrics.get_requests_by_type(),
                    "by_route": self._request_metrics.get_requests_by_route(),
                    "recent_errors": self._request_metrics.get_recent_errors(),
                },
                "recall": self._recall_metrics.get_recall_effectiveness(),
                "llm": {
                    "call_count": self._llm_call_count,
                    "avg_tokens": round(avg_llm_tokens, 1),
                    "avg_latency_ms": round(avg_llm_latency, 2),
                },
                "connections": {
                    "active": self._active_connections,
                },
                "memory": {
                    "usage_bytes": self._memory_usage_bytes,
                },
            }

    def reset(self) -> None:
        """重置所有指标"""
        with self._lock:
            self._request_metrics = RequestMetrics()
            self._recall_metrics = RecallMetrics()
            self._llm_call_count = 0
            self._llm_total_tokens = 0
            self._llm_total_latency_ms = 0.0
            self._active_connections = 0
            self._memory_usage_bytes = None


# 全局单例
_global_collector: Optional[MetricsCollector] = None


def get_metrics_collector() -> MetricsCollector:
    """获取全局指标收集器"""
    global _global_collector
    if _global_collector is None:
        _global_collector = MetricsCollector()
    return _global_collector
