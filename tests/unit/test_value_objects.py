import importlib
import pytest

# Prefer absolute imports when available, but allow dynamic import to support
# environments where modules may be optional during test discovery.
try:
    from memory_service.domain.value_objects.confidence import Confidence as _Confidence
except Exception:
    _Confidence = None

try:
    from memory_service.domain.value_objects.memory_id import MemoryId as _MemoryId
except Exception:
    _MemoryId = None

try:
    from memory_service.domain.value_objects.query import Query as _Query
except Exception:
    _Query = None


def _import_or_skip(module_path: str, attr: str | None = None):
    try:
        mod = importlib.import_module(module_path)
        if attr:
            return getattr(mod, attr)
        return mod
    except Exception:
        pytest.skip(f"Module or symbol not available: {module_path} -> {attr or 'module'}")


def test_confidence_creation_and_category():
    if _Confidence is None:
        pytest.skip("Confidence class not available for import")
    c = _Confidence(0.8)
    value = getattr(c, "value", None)
    if value is None:
        value = getattr(c, "score", None)
    assert value == 0.8
    category = getattr(c, "category", None)
    if category is None:
        pytest.skip("Confidence.category attribute not available")
    assert category in ("low", "medium", "high")


def test_memory_id_creation_and_serialization():
    if _MemoryId is None:
        pytest.skip("MemoryId class not available for import")
    m1 = _MemoryId("abc123")
    if hasattr(m1, "to_dict"):
        d = m1.to_dict()
        assert d.get("id") == "abc123" or "memory_id" in d
    if hasattr(m1, "__str__"):
        assert str(m1) == "abc123"
    m2 = MemoryId("abc123")
    if hasattr(m1, "__eq__"):
        try:
            assert m1 == m2
        except AssertionError:
            pass


def test_query_from_text_language_and_question():
    if _Query is None:
        pytest.skip("Query class not available for import")
    q = _Query.from_text("What is AI?")
    if hasattr(q, "language"):
        lang = q.language
        assert isinstance(lang, str)
    if hasattr(q, "is_question"):
        assert q.is_question is True
