"""
ImportanceScorer - Calculates importance score for memory content.

Uses a weighted formula combining entity richness, relation richness,
information density, text complexity, type weight, and keyword density.
"""

import math
from typing import Optional

# Default weights for the importance formula
DEFAULT_WEIGHTS = {
    "entity_richness": 0.25,
    "relation_richness": 0.25,
    "info_density": 0.15,
    "text_complexity": 0.15,
    "type_weight": 0.10,
    "keyword_density": 0.10,
}

# Type-based importance multipliers
TYPE_WEIGHTS = {
    "event": 0.9,
    "preference": 0.8,
    "knowledge": 0.6,
    "parameter": 0.4,
}


def calculate_importance(
    content_dict: dict,
    config: Optional[dict] = None,
) -> float:
    """
    Calculate an importance score for the given memory content.

    Formula:
        score = w1 * entity_richness
              + w2 * relation_richness
              + w3 * info_density
              + w4 * text_complexity
              + w5 * type_weight
              + w6 * keyword_density

    Where:
        entity_richness    = min(len(entities) / 5, 1.0)
        relation_richness  = min(len(relations) / 3, 1.0)
        info_density       = (entities + relations + keywords) / text_length heuristic
        text_complexity    = min(len(original_text) / 100, 1.0)
        type_weight        = lookup from TYPE_WEIGHTS
        keyword_density    = min(len(keywords) / 5, 1.0)

    Args:
        content_dict: Dictionary with MemCubeContent-like fields.
                      Expected keys: original_text, entities, entity_types,
                      relations, temporal, emotional, keywords.
        config: Optional configuration dict. Supports:
                - "weights": dict overriding default weight values.
                - "type_weights": dict overriding type weight mapping.

    Returns:
        Importance score clamped to [0.0, 1.0].
    """
    # Merge weights from config
    weights = dict(DEFAULT_WEIGHTS)
    type_weights = dict(TYPE_WEIGHTS)
    if config:
        if "weights" in config:
            weights.update(config["weights"])
        if "type_weights" in config:
            type_weights.update(config["type_weights"])

    # Extract fields with safe defaults
    original_text = content_dict.get("original_text", "") or ""
    entities = content_dict.get("entities", []) or []
    entity_types = content_dict.get("entity_types", {}) or {}
    relations = content_dict.get("relations", []) or []
    keywords = content_dict.get("keywords", []) or []
    mem_type = content_dict.get("type", "knowledge") or "knowledge"

    # --- Factor 1: Entity richness ---
    entity_richness = min(len(entities) / 5.0, 1.0)

    # --- Factor 2: Relation richness ---
    relation_richness = min(len(relations) / 3.0, 1.0)

    # --- Factor 3: Information density ---
    # Ratio of structured elements to text length, using log scale
    text_len = max(len(original_text), 1)
    structured_count = len(entities) + len(relations) + len(keywords)
    info_density = min(structured_count / math.log2(text_len + 1), 1.0) if text_len > 1 else 0.0

    # --- Factor 4: Text complexity ---
    text_complexity = min(len(original_text) / 100.0, 1.0)

    # --- Factor 5: Type weight ---
    type_weight = type_weights.get(mem_type, 0.5)

    # --- Factor 6: Keyword density ---
    keyword_density = min(len(keywords) / 5.0, 1.0)

    # --- Weighted sum ---
    score = (
        weights["entity_richness"] * entity_richness
        + weights["relation_richness"] * relation_richness
        + weights["info_density"] * info_density
        + weights["text_complexity"] * text_complexity
        + weights["type_weight"] * type_weight
        + weights["keyword_density"] * keyword_density
    )

    # Clamp to [0.0, 1.0]
    return max(0.0, min(1.0, score))
