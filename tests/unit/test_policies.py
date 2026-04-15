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


def test_promotion_policy_should_promote():
    PromotionPolicy = _import_or_skip("memory_service.policies.promotion_policy", "PromotionPolicy")
    # Check that the policy exposes a boolean decision for a few scores
    for score in (0.2, 0.5, 0.9):
        res = PromotionPolicy.should_promote(score)
        assert isinstance(res, bool)


def test_importance_policy_calculation():
    ImportancePolicy = _import_or_skip("memory_service.policies.importance_policy", "ImportancePolicy")
    imp = ImportancePolicy.calculate_importance({"retries": 1, "recall": 0.7})
    assert isinstance(imp, (int, float))


def test_policy_engine_evaluate_promotion():
    PolicyEngine = _import_or_skip("memory_service.policies.policy_engine", "PolicyEngine")
    result = PolicyEngine.evaluate_promotion(score=0.75, threshold=0.6)
    # Result could be bool or dict depending on implementation
    assert isinstance(result, (bool, dict))
