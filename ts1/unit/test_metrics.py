"""
Unit tests for memory_service.metrics

Covers:
- RequestMetrics: record, total, success_rate, error_count, latency percentiles,
  by_type, by_route, recent_errors, time_window_records
- RecallMetrics: record_recall, total_recalls, hit_rate_by_layer, fast_path_rate,
  degradation_rate, degradation_reasons, recall_effectiveness
- MetricsCollector: composite summary, LLM recording, connections, memory, reset
"""

from __future__ import annotations

import time
from typing import Any, Dict

import pytest

from memory_service.metrics.request_metrics import RequestMetrics
from memory_service.metrics.recall_metrics import RecallMetrics
from memory_service.metrics.metrics_collector import MetricsCollector


# ==================== RequestMetrics ====================


class TestRequestMetrics:
    def test_empty_state(self):
        rm = RequestMetrics()
        assert rm.get_total_requests() == 0
        assert rm.get_success_rate() == 1.0  # no requests => 100% rate
        assert rm.get_error_count() == 0
        assert rm.get_average_latency() == 0.0
        assert rm.get_p50_latency() == 0.0
        assert rm.get_p95_latency() == 0.0

    def test_record_success(self):
        rm = RequestMetrics()
        rm.record_request("r1", "query", "/recall", 50.0, success=True)
        assert rm.get_total_requests() == 1
        assert rm.get_success_rate() == 1.0
        assert rm.get_error_count() == 0

    def test_record_failure(self):
        rm = RequestMetrics()
        rm.record_request("r1", "query", "/recall", 100.0, success=False, error_type="timeout")
        assert rm.get_total_requests() == 1
        assert rm.get_success_rate() == 0.0
        assert rm.get_error_count() == 1

    def test_mixed_success_failure_rate(self):
        rm = RequestMetrics()
        for i in range(4):
            rm.record_request(f"r{i}", "query", "/recall", 10.0, success=True)
        rm.record_request("r4", "query", "/recall", 10.0, success=False, error_type="err")
        assert rm.get_total_requests() == 5
        assert rm.get_success_rate() == pytest.approx(0.8)
        assert rm.get_error_count() == 1

    def test_average_latency(self):
        rm = RequestMetrics()
        rm.record_request("r1", "query", "/recall", 100.0, success=True)
        rm.record_request("r2", "query", "/recall", 200.0, success=True)
        assert rm.get_average_latency() == pytest.approx(150.0)

    def test_percentile_latency(self):
        rm = RequestMetrics()
        for i in range(1, 11):
            rm.record_request(f"r{i}", "query", "/recall", float(i * 10), success=True)
        p50 = rm.get_p50_latency()
        p95 = rm.get_p95_latency()
        assert p50 > 0
        assert p95 >= p50

    def test_requests_by_type(self):
        rm = RequestMetrics()
        rm.record_request("r1", "query", "/a", 10.0, True)
        rm.record_request("r2", "write", "/b", 10.0, True)
        rm.record_request("r3", "query", "/c", 10.0, True)
        by_type = rm.get_requests_by_type()
        assert by_type["query"] == 2
        assert by_type["write"] == 1

    def test_requests_by_route(self):
        rm = RequestMetrics()
        rm.record_request("r1", "query", "/recall", 10.0, True)
        rm.record_request("r2", "query", "/write", 10.0, True)
        by_route = rm.get_requests_by_route()
        assert by_route["/recall"] == 1
        assert by_route["/write"] == 1

    def test_recent_errors(self):
        rm = RequestMetrics()
        rm.record_request("r1", "query", "/a", 10.0, False, error_type="timeout")
        rm.record_request("r2", "query", "/b", 20.0, True)
        rm.record_request("r3", "query", "/c", 30.0, False, error_type="server_error")
        errors = rm.get_recent_errors(limit=5)
        assert len(errors) == 2
        # Most recent error first
        assert errors[0]["error_type"] == "server_error"

    def test_time_window_records(self):
        rm = RequestMetrics()
        rm.record_request("r1", "query", "/a", 10.0, True)
        # All records should be within the default 1h window
        records = rm.get_time_window_records(window_seconds=3600)
        assert len(records) >= 1


# ==================== RecallMetrics ====================


class TestRecallMetrics:
    def test_empty_state(self):
        rm = RecallMetrics()
        assert rm.get_total_recalls() == 0
        assert rm.get_average_recall_latency() == 0.0
        assert rm.get_hit_rate_by_layer() == {}
        assert rm.get_fast_path_hit_rate() == 0.0
        assert rm.get_degradation_rate() == 0.0
        assert rm.get_degradation_reasons() == {}

    def test_record_single_recall(self):
        rm = RecallMetrics()
        rm.record_recall(
            request_id="r1",
            layers_queried=["short_term", "mid_term"],
            results_per_layer={"short_term": 3, "mid_term": 1},
            total_hits=4,
            latency_ms=50.0,
        )
        assert rm.get_total_recalls() == 1
        assert rm.get_average_recall_latency() == pytest.approx(50.0)

    def test_hit_rate_by_layer(self):
        rm = RecallMetrics()
        rm.record_recall("r1", ["short_term"], {"short_term": 5}, 5, 10.0)
        rm.record_recall("r2", ["short_term"], {"short_term": 0}, 0, 10.0)
        hit_rates = rm.get_hit_rate_by_layer()
        assert "short_term" in hit_rates
        assert hit_rates["short_term"] == pytest.approx(0.5)

    def test_fast_path_hit_rate(self):
        rm = RecallMetrics()
        rm.record_recall("r1", ["short_term"], {"short_term": 1}, 1, 5.0, fast_path=True)
        rm.record_recall("r2", ["short_term"], {"short_term": 1}, 1, 10.0, fast_path=False)
        assert rm.get_fast_path_hit_rate() == pytest.approx(0.5)

    def test_degradation_rate(self):
        rm = RecallMetrics()
        rm.record_recall("r1", ["short_term"], {"short_term": 1}, 1, 10.0, degraded=True)
        rm.record_recall("r2", ["short_term"], {"short_term": 1}, 1, 10.0, degraded=False)
        assert rm.get_degradation_rate() == pytest.approx(0.5)

    def test_degradation_reasons(self):
        rm = RecallMetrics()
        rm.record_recall("r1", [], {}, 0, 10.0, degraded=True, degradation_reasons=["redis_down"])
        rm.record_recall("r2", [], {}, 0, 10.0, degraded=True, degradation_reasons=["redis_down", "timeout"])
        reasons = rm.get_degradation_reasons()
        assert reasons["redis_down"] == 2
        assert reasons["timeout"] == 1

    def test_recall_effectiveness_empty(self):
        rm = RecallMetrics()
        eff = rm.get_recall_effectiveness()
        assert eff["score"] == 0.0
        assert eff["total_recalls"] == 0

    def test_recall_effectiveness_with_data(self):
        rm = RecallMetrics()
        rm.record_recall("r1", ["short_term"], {"short_term": 5}, 5, 100.0)
        eff = rm.get_recall_effectiveness()
        assert eff["total_recalls"] == 1
        assert eff["score"] > 0.0
        assert eff["average_hits_per_query"] == pytest.approx(5.0)
        assert eff["degradation_rate"] == 0.0


# ==================== MetricsCollector ====================


class TestMetricsCollector:
    def test_initial_state(self):
        mc = MetricsCollector()
        summary = mc.get_summary()
        assert summary["requests"]["total"] == 0
        assert summary["recall"]["score"] == 0.0
        assert summary["llm"]["call_count"] == 0
        assert summary["connections"]["active"] == 0
        assert summary["memory"]["usage_bytes"] is None

    def test_record_llm_call(self):
        mc = MetricsCollector()
        mc.record_llm_call(prompt_tokens=100, completion_tokens=50, latency_ms=200.0)
        mc.record_llm_call(prompt_tokens=200, completion_tokens=100, latency_ms=300.0)
        summary = mc.get_summary()
        assert summary["llm"]["call_count"] == 2
        assert summary["llm"]["avg_tokens"] == pytest.approx(225.0)
        assert summary["llm"]["avg_latency_ms"] == pytest.approx(250.0)

    def test_llm_avg_zero_when_no_calls(self):
        mc = MetricsCollector()
        summary = mc.get_summary()
        assert summary["llm"]["avg_tokens"] == 0
        assert summary["llm"]["avg_latency_ms"] == 0.0

    def test_connections_increment_decrement(self):
        mc = MetricsCollector()
        mc.increment_connections()
        mc.increment_connections()
        assert mc.get_summary()["connections"]["active"] == 2
        mc.decrement_connections()
        assert mc.get_summary()["connections"]["active"] == 1

    def test_connections_never_negative(self):
        mc = MetricsCollector()
        mc.decrement_connections()  # below zero
        assert mc.get_summary()["connections"]["active"] == 0

    def test_memory_usage(self):
        mc = MetricsCollector()
        mc.set_memory_usage(1024)
        assert mc.get_summary()["memory"]["usage_bytes"] == 1024

    def test_reset_clears_all(self):
        mc = MetricsCollector()
        mc.record_llm_call(100, 50, 200.0)
        mc.increment_connections()
        mc.set_memory_usage(2048)
        mc.request_metrics.record_request("r1", "query", "/a", 10.0, True)
        mc.recall_metrics.record_recall("r1", [], {}, 0, 10.0)

        mc.reset()
        summary = mc.get_summary()
        assert summary["llm"]["call_count"] == 0
        assert summary["connections"]["active"] == 0
        assert summary["memory"]["usage_bytes"] is None
        assert summary["requests"]["total"] == 0
        assert summary["recall"]["total_recalls"] == 0

    def test_composite_summary_includes_sub_metrics(self):
        mc = MetricsCollector()
        mc.request_metrics.record_request("r1", "query", "/recall", 50.0, True)
        mc.recall_metrics.record_recall("r1", ["short_term"], {"short_term": 3}, 3, 30.0)
        mc.record_llm_call(10, 20, 100.0)

        summary = mc.get_summary()
        assert summary["requests"]["total"] == 1
        assert summary["requests"]["success_rate"] == pytest.approx(1.0)
        assert summary["recall"]["total_recalls"] == 1
        assert summary["llm"]["call_count"] == 1
