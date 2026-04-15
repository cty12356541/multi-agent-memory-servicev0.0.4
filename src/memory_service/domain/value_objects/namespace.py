"""Namespace value object with basic validation and string formatting.

This VO represents a multi-tenant namespace for memory work:
- tenant_id/workspace_id/agent_name
- optional: /team_id before agent_name
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
import re


ALLOWED = re.compile(r"^[A-Za-z0-9_.-]+$")


@dataclass(frozen=True)
class Namespace:
    tenant_id: str
    workspace_id: str
    agent_name: str
    team_id: Optional[str] = None

    def __post_init__(self) -> None:
        for field in (self.tenant_id, self.workspace_id, self.agent_name):
            if not isinstance(field, str) or not field or not ALLOWED.match(field):
                raise ValueError("Namespace components must be non-empty and contain only alphanumeric characters, _ . -")
        if self.team_id is not None and (not isinstance(self.team_id, str) or not self.team_id or not ALLOWED.match(self.team_id)):
            raise ValueError("team_id must be a non-empty string with valid characters")

    def to_string(self) -> str:
        if self.team_id:
            return f"{self.tenant_id}/{self.workspace_id}/{self.team_id}/{self.agent_name}"
        return f"{self.tenant_id}/{self.workspace_id}/{self.agent_name}"

    @classmethod
    def from_string(cls, s: str) -> "Namespace":
        parts = s.strip().split("/")
        if len(parts) == 4:
            tenant, workspace, team, agent = parts
            return cls(tenant, workspace, agent, team)
        if len(parts) == 3:
            tenant, workspace, agent = parts
            return cls(tenant, workspace, agent, None)
        raise ValueError("Invalid namespace string format. Expected 'tenant/workspace/agent' or 'tenant/workspace/team/agent'")


# Re-export compatibility: allow importing the core Namespace type if needed
from memory_service.core.namespace import Namespace as CoreNamespace  # type: ignore

__all__ = ["Namespace", "CoreNamespace"]
