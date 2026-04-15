"""
Multi-Agent Memory Service v0.0.3

A universal memory service for AI agents and multi-agent systems.
"""

__version__ = "0.0.3"
__author__ = "Memory Service Team"

from .core.config import get_config, ServiceConfig
from .core.exceptions import MemoryServiceError

__all__ = [
    "get_config",
    "ServiceConfig",
    "MemoryServiceError",
]
