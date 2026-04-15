"""
召回指标收集

跟踪召回命中率、降级率和各层效果
"""

import threading
import time
from collections import deque
from typing import Any, Deque, Dict, List, Optional


class RecallMetrics:
    """召回指标收集器（线程安全）"""

    def __init__(self, max_history: int = 10000):
        self._lock = threading.Lock()
        self._history: Deque[Dict[str, Any]] = deque(maxlen=max_history)
        self._total_recalls = 0
        self._fast_path_count = 0

    def record_recall(
        self,
        request_id: str,
        layers_queried: List[str],
        results_per_layer: Dict[str, int],
        total_hits: int,
        latency_ms: float,
        degraded: bool = False,
        degradation_reasons: Optional[List[str]] = None,
        fast_path: bool = False,
    ) -> None:
        """记录一次召回"""
        record = {
            "request_id": request_id,
            "layers_queried": layers_queried,
            "results_per_layer": results_per_layer,
            "total_hits": total_hits,
            "latency_ms": latency_ms,
            "degraded": degraded,
            "degradation_reasons": degradation_reasons or [],
            "fast_path": fast_path,
            "timestamp": time.time(),
        }
        with self._lock:
            self._history.append(record)
            self._total_recalls += 1
            if fast_path:
                self._fast_path_count += 1

    def get_total_recalls(self) -> int:
        with self._lock:
            return self._total_recalls

    def get_average_recall_latency(self) -> float:
        with self._lock:
            if not self._history:
                return 0.0
            latencies = [r["latency_ms"] for r in self._history]
            return sum(latencies) / len(latencies)

    def get_hit_rate_by_layer(self) -> Dict[str, float]:
        """各层命中率（有结果的查询占比）"""
        with self._lock:
            if not self._history:
                return {}
            layer_hits: Dict[str, int] = {}
            layer_total: Dict[str, int] = {}
            for r in self._history:
                for layer in r.get("layers_queried", []):
                    layer_total[layer] = layer_total.get(layer, 0) + 1
                    results = r.get("results_per_layer", {})
                    if results.get(layer, 0) > 0:
                        layer_hits[layer] = layer_hits.get(layer, 0) + 1
            return {
                layer: (layer_hits.get(layer, 0) / total if total > 0 else 0.0)
                for layer, total in layer_total.items()
            }

    def get_fast_path_hit_rate(self) -> float:
        with self._lock:
            if self._total_recalls == 0:
                return 0.0
            return self._fast_path_count / self._total_recalls

    def get_degradation_rate(self) -> float:
        with self._lock:
            if not self._history:
                return 0.0
            degraded = sum(1 for r in self._history if r.get("degraded", False))
            return degraded / len(self._history)

    def get_degradation_reasons(self) -> Dict[str, int]:
        with self._lock:
            reasons: Dict[str, int] = {}
            for r in self._history:
                for reason in r.get("degradation_reasons", []):
                    reasons[reason] = reasons.get(reason, 0) + 1
            return reasons

    def get_recall_effectiveness(self) -> Dict[str, Any]:
        """综合召回效果评估"""
        with self._lock:
            if not self._history:
                return {"score": 0.0, "total_recalls": 0}
            total = len(self._history)
            avg_hits = sum(r.get("total_hits", 0) for r in self._history) / total
            degraded_rate = sum(1 for r in self._history if r.get("degraded", False)) / total
            avg_latency = sum(r["latency_ms"] for r in self._history) / total

            # 综合评分: 命中越高越好，降级越低越好，延迟越低越好
            score = min(1.0, avg_hits / 10) * (1 - degraded_rate) * max(0.1, 1 - avg_latency / 5000)

            return {
                "score": round(score, 3),
                "total_recalls": self._total_recalls,
                "average_hits_per_query": round(avg_hits, 2),
                "degradation_rate": round(degraded_rate, 3),
                "average_latency_ms": round(avg_latency, 2),
                "fast_path_rate": round(self._fast_path_count / total, 3) if total else 0.0,
            }
