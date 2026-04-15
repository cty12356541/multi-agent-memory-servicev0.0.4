"""MemoryId and simple ID alias types for the domain layer.

MemoryId is an immutable, UUID-based identifier. It supports creation of a new
ID via MemoryId.new(), string representation, and dictionary-based
serialization.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Dict, Any


@dataclass(frozen=True)
class MemoryId:
    value: str

    @staticmethod
    def new() -> "MemoryId":
        """Create a new UUID4-based MemoryId."""
        return MemoryId(str(uuid.uuid4()))

    def __str__(self) -> str:
        return self.value

    def to_dict(self) -> Dict[str, Any]:
        return {"memory_id": self.value}

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "MemoryId":
        return cls(d["memory_id"])

    @classmethod
    def from_string(cls, s: str) -> "MemoryId":
        return cls(s)


# Simple type aliases for common identifiers
RequestId = str
TraceId = str
SessionId = str
