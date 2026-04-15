"""
Multi-Filter - Multi-dimensional filters for memory retrieval.

Supports filtering by:
- Entity (exact match)
- Entity type (contains)
- Time range
- Relation type

This module does NOT call any LLM APIs - completely LLM-free.
"""

import logging
from typing import Optional, Any

logger = logging.getLogger(__name__)


class MultiFilter:
    """Multi-dimensional filter builder."""
    
    def __init__(self):
        """Initialize filter."""
        self.filters = {}
    
    def add_entity_filter(self, entities: list[str]) -> "MultiFilter":
        """Filter by entities (contains any)."""
        if entities:
            self.filters["entities"] = {"$in": entities}
        return self
    
    def add_entity_exact_filter(self, entity: str) -> "MultiFilter":
        """Filter by exact entity match."""
        self.filters["entities"] = entity
        return self
    
    def add_time_filter(
        self, 
        time_type: str, 
        value: int
    ) -> "MultiFilter":
        """
        Filter by time range.
        
        Args:
            time_type: "days", "weeks", "months", "years"
            value: offset value
        """
        self.filters["time_range"] = {"type": time_type, "value": value}
        return self
    
    def add_relation_filter(self, relation_types: list[str]) -> "MultiFilter":
        """Filter by relation types."""
        if relation_types:
            self.filters["relation_types"] = {"$in": relation_types}
        return self
    
    def add_keyword_filter(self, keywords: list[str]) -> "MultiFilter":
        """Filter by keywords (contains any)."""
        if keywords:
            self.filters["keywords"] = {"$in": keywords}
        return self
    
    def build(self) -> dict:
        """Build filter dict."""
        return self.filters
    
    def clear(self) -> "MultiFilter":
        """Clear all filters."""
        self.filters = {}
        return self


def create_filter(
    entities: Optional[list[str]] = None,
    time_range: Optional[dict] = None,
    keywords: Optional[list[str]] = None,
) -> dict:
    """
    Convenience function to create filter.
    
    Args:
        entities: Entity list
        time_range: Time range dict
        keywords: Keyword list
    
    Returns:
        Filter dict
    """
    f = MultiFilter()
    if entities:
        f.add_entity_filter(entities)
    if time_range:
        f.add_time_filter(time_range.get("type", "days"), time_range.get("value", 0))
    if keywords:
        f.add_keyword_filter(keywords)
    return f.build()