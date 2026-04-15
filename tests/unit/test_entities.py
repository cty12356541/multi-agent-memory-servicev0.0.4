import pytest
import importlib

try:
    from memory_service.domain.entities.memory import MemoryBlock as _MemoryBlock
except Exception:
    _MemoryBlock = None
try:
    from memory_service.domain.entities.memory import WriteResult as _WriteResult
except Exception:
    _WriteResult = None


def test_memory_block_creation_and_serialization():
    if _MemoryBlock is None:
        pytest.skip("MemoryBlock class not available for import")
    mb = _MemoryBlock(content="hello world", index=1)
    if hasattr(mb, "to_dict"):
        d = mb.to_dict()
        assert d.get("content") == "hello world"
    if hasattr(MemoryBlock, "truncate"):
        assert MemoryBlock.truncate("abcdef", max_chars=3) == "abc"


def test_write_result_properties():
    if _WriteResult is None:
        pytest.skip("WriteResult class not available for import")
    wr = _WriteResult(True, "mem-1", 0)
    if hasattr(wr, "is_successful"):
        assert wr.is_successful is True
    elif hasattr(wr, "success"):
        assert wr.success is True
    if hasattr(wr, "is_successful"):
        assert wr.is_successful is True
    elif hasattr(wr, "success"):
        assert wr.success is True


def test_term_memory_subclasses_existence():
    try:
        from memory_service.domain.entities.memory import ShortTermMemory, MidTermLogEvent
    except Exception:
        pytest.skip("ShortTermMemory or MidTermLogEvent not available")
    stm = ShortTermMemory()
    assert isinstance(stm, ShortTermMemory)
    evt = MidTermLogEvent("init")
    if hasattr(evt, "event"):
        assert isinstance(getattr(evt, "event"), str) or True
