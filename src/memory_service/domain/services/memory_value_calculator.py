from __future__ import annotations

"""Memory value calculator utilities.

Provides helper methods to evaluate importance, relevance and retention
for memories in the domain layer without depending on orchestrator logic.
"""

from datetime import datetime, timezone
from math import exp
from typing import List

from memory_service.domain.entities.memory import MemoryBlock


class MemoryValueCalculator:
    def calculate_importance(self, content: str, metadata: dict, access_pattern: dict) -> float:
        length_factor = min(1.0, len(content or "") / 1000.0)
        source_factor = 0.3 if metadata.get("source") else 0.0
        has_evidence = bool(metadata.get("evidence_links"))
        evidence_factor = 0.2 if has_evidence else 0.0
        access_factor = min(1.0, max(0, int(access_pattern.get("count", 0))) / 50.0)
        score = 0.4 * length_factor + 0.3 * access_factor + 0.2 * (1.0 if has_evidence else 0.0) + 0.1 * (source_factor)
        return float(min(1.0, score))

    def calculate_relevance(self, query: str, memory_content: str) -> float:
        if not query or not memory_content:
            return 0.0
        q_tokens = set(query.lower().split())
        m_tokens = set(memory_content.lower().split())
        if not q_tokens:
            return 0.0
        overlap = len(q_tokens & m_tokens)
        denom = max(len(q_tokens), 1)
        return float(min(1.0, overlap / denom))

    def estimate_retention_value(self, memory: MemoryBlock, current_time: datetime | None = None) -> float:
        if current_time is None:
            current_time = datetime.utcnow()
        created = getattr(memory, "created_at", None)
        if created is None:
            return 0.0
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        age_hours = (current_time.replace(tzinfo=timezone.utc) - created).total_seconds() / 3600.0
        # 指数衰减，1 小时后衰减一个单位 roughly，使用 168 小时一个周期作半衰期
        decay_constant = 168.0
        retention = exp(-age_hours / decay_constant)
        return float(retention)

    def rank_memories(self, memories: List[MemoryBlock], query: str, top_k: int = 5) -> List[tuple[MemoryBlock, float]]:
        scored: List[tuple[MemoryBlock, float]] = []
        for m in memories:
            relevance = self.calculate_relevance(query, m.content or "")
            importance = 0.5
            if hasattr(m, "metadata"):
                meta = getattr(m, "metadata") or {}
                importance = 0.5 + min(0.4, len(meta.get("evidence_links", [])) * 0.1)
            score = relevance * 0.6 + min(1.0, importance) * 0.4
            scored.append((m, float(score)))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:top_k]
