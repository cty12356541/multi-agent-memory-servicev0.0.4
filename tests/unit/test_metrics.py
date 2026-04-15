import pytest
import importlib


def _import_or_skip(module_path: str, attr: str | None = None):
    try:
        mod = importlib.import_module(module_path)
        if attr:
            return getattr(mod, attr)
        return mod
    except Exception:
        pytest.skip(f"Module not available: {module_path} -> {attr or 'module'}")


def test_metrics_collector_record_and_summary():
    MetricsCollector = _import_or_skip("memory_service.metrics.metrics_collector", "MetricsCollector")
    mc = MetricsCollector()
    mc.record_request("/endpoint", True)
    summary = mc.get_summary()
    assert isinstance(summary, dict)


def test_recall_metrics_record_and_effectiveness():
    RecallMetrics = _import_or_skip("memory_service.metrics.metrics_collector", "RecallMetrics")
    rm = RecallMetrics()
    rm.record_recall("test", 0.85)
    eff = rm.get_recall_effectiveness()
    assert isinstance(eff, float)
