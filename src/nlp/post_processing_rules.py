"""
Post-Processing Rules Engine - NLP output refinement between HanLP and storage.

Sits between HanLP NLP output and MemCube storage layers. Applies deterministic
rule-based transformations to entities and relations without any external API calls.

Rules (execution order):
1. filter_single_char_entities — remove single-character noise entities
2. correct_ner_labels — fix mislabeled entities using domain dictionary
3. extract_attribute_value_triples — extract measurement SPO triples from text
4. normalize_predicates — canonicalize predicate labels
5. score_spo_quality — attach quality scores to every triple

All functions are pure: no side effects, no external API calls, no LLM usage.
"""

import logging
import re
from typing import Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Type aliases matching hanlp_engine conventions
# ---------------------------------------------------------------------------
Entity = tuple[str, str, float]       # (text, type, confidence)
Relation = tuple[str, str, str]       # (subject, predicate, object)
ScoredRelation = tuple[str, str, str, float]  # (subject, predicate, object, quality_score)

# Regex for measurement values: ±4N, 1.3m, 10kg, 8ms, 3.5GHz, -20dB, ±0.5%, 100mL, etc.
_MEASUREMENT_RE = re.compile(
    r"[±\+\-]?\s*\d+(?:\.\d+)?\s*"
    r"(?:[a-zA-Z°%‰]+"
    r"|[\u4e00-\u9fff]{1,2})"          # e.g. 米, 秒, 牛
)

# Chinese attribute-value patterns
# Pattern A: "X的Y是Z" / "X的Y为Z"
_ATTR_VALUE_PATTERN_A = re.compile(
    r"(?P<subject>.+?)的(?P<attr>.+?)(?:是|为|等于?)(?P<value>[±\+\-]?\s*\d+(?:\.\d+)?\s*[a-zA-Z°%‰\u4e00-\u9fff]*)"
)
# Pattern B: "X Y为Z" (e.g. "延迟 8ms", "温度为80°C")
_ATTR_VALUE_PATTERN_B = re.compile(
    r"(?P<subject>\S+)\s+(?P<attr>\S+?)(?:为|是|=)(?P<value>[±\+\-]?\s*\d+(?:\.\d+)?\s*[a-zA-Z°%‰\u4e00-\u9fff]*)"
)
# Pattern C: "X Y Z" where Z is a measurement (e.g. "重量 10kg")
_ATTR_VALUE_PATTERN_C = re.compile(
    r"(?P<subject>\S+)\s+(?P<value>[±\+\-]?\s*\d+(?:\.\d+)?\s*[a-zA-Z°%‰\u4e00-\u9fff]{0,3})"
)

# Predicates considered low-specificity (generic co-occurrence)
_LOW_SPECIFICITY_PREDICATES = frozenset({
    "co_occur", "related_to", "depends_on", "coordinated",
})

# Valid entity types (from TYPE_MAP + new PARAMETER)
VALID_ENTITY_TYPES = frozenset({
    "PERSON", "LOCATION", "ORGANIZATION", "DATE", "EVENT",
    "PRODUCT", "TECHNOLOGY", "ROLE", "PARAMETER",
})


# ---------------------------------------------------------------------------
# Rule 1: filter_single_char_entities
# ---------------------------------------------------------------------------
def filter_single_char_entities(
    entities: list[Entity],
    whitelist: Optional[set[str]] = None,
) -> list[Entity]:
    """Remove single-character entities that are likely noise.

    Keeps entities whose text is more than one character long, OR whose
    text appears in the *whitelist* set.  Single-char CJK punctuation or
    common function words are filtered out unless whitelisted.

    Args:
        entities: List of (text, type, confidence) tuples.
        whitelist: Optional set of single-char strings to preserve.

    Returns:
        Filtered list with single-character entities removed.
    """
    _whitelist = whitelist or set()
    filtered = [
        (text, etype, conf)
        for text, etype, conf in entities
        if len(text) > 1 or text in _whitelist
    ]
    removed = len(entities) - len(filtered)
    if removed > 0:
        logger.debug("Filtered %d single-char entities", removed)
    return filtered


# ---------------------------------------------------------------------------
# Rule 2: correct_ner_labels
# ---------------------------------------------------------------------------
def correct_ner_labels(
    entities: list[Entity],
    domain_dict: Optional[dict[str, str]] = None,
) -> list[Entity]:
    """Correct NER entity labels using domain dictionary heuristics.

    Applies the following corrections:
    - Map labels via ``domain_dict["entity_type_map"]`` if provided.
    - Re-label measurement-value entities as PARAMETER.
    - Validate against known valid types.

    Args:
        entities: List of (text, type, confidence) tuples.
        domain_dict: Optional dictionary with key ``"entity_type_map"``
            mapping raw type strings to canonical types.

    Returns:
        Entities with corrected type labels.
    """
    type_map = (domain_dict or {}).get("entity_type_map", {})

    corrected: list[Entity] = []
    for text, etype, conf in entities:
        new_type = etype

        # Domain-supplied mapping: text-based lookup is more specific, check first
        if text in type_map:
            new_type = type_map[text]
        elif etype in type_map:
            new_type = type_map[etype]

        # Detect measurement values → PARAMETER
        if new_type not in ("PARAMETER",) and _MEASUREMENT_RE.fullmatch(text.strip()):
            new_type = "PARAMETER"

        # Validate against known types; leave unknown types unchanged
        # but log a warning for visibility
        if new_type not in VALID_ENTITY_TYPES:
            logger.warning(
                "Unknown entity type '%s' for entity '%s'; keeping as-is",
                new_type, text,
            )

        corrected.append((text, new_type, conf))

    return corrected


# ---------------------------------------------------------------------------
# Rule 3: extract_attribute_value_triples
# ---------------------------------------------------------------------------
def extract_attribute_value_triples(
    entities: list[Entity],
    relations: list[Relation],
    original_text: str,
    domain_dict: Optional[dict[str, str]] = None,
) -> list[Relation]:
    """Extract attribute-value SPO triples from Chinese text patterns.

    Domain-specific patterns (from ``domain_dict["attribute_patterns"]``) are
    applied **first** with higher priority.  Then generic built-in patterns:

    - "X的Y是Z"  (X's Y is Z)
    - "X Y为Z"   (X Y is Z)
    - "X Y Z"    (X Y Z, where Z is a measurement)

    Where Z is a measurement value (PARAMETER entity).  Extracted triples
    are of the form (subject_entity, attribute_name, measurement_value).

    Each entry in ``attribute_patterns`` is a dict with:
    - ``regex`` (required): compiled regex string.
    - ``attr_name`` (optional): fixed attribute name for all matches.
    - ``attr_group`` (optional): regex group name/index for attribute.
    - ``value_group`` (optional): regex group name/index for value.

    Args:
        entities: Current entity list (may already contain PARAMETER entities).
        relations: Current relation list to extend.
        original_text: Source text to scan for patterns.
        domain_dict: Optional dict with ``"attribute_aliases"``,
            ``"attribute_patterns"`` keys.

    Returns:
        New list combining original relations plus extracted attribute-value triples.
    """
    if not original_text:
        return list(relations)

    # Normalize relations to 3-tuples (HanLP may produce 4-tuple with deprel)
    normalized_relations = []
    for r in relations:
        if len(r) >= 3:
            normalized_relations.append((r[0], r[1], r[2]))
    relations = normalized_relations

    attr_aliases: dict[str, str] = (domain_dict or {}).get("attribute_aliases", {})
    domain_patterns: list[dict] = (domain_dict or {}).get("attribute_patterns", [])

    # Build lookup of known entity texts for matching
    entity_texts = {text for text, _, _ in entities}

    new_triples: list[Relation] = []
    seen: set[tuple[str, str, str]] = {
        (s, p, o) for s, p, o in relations
    }

    def _add_triple(s: str, p: str, o: str) -> None:
        key = (s, p, o)
        if key not in seen:
            seen.add(key)
            new_triples.append((s, p, o))

    # --- Domain-specific patterns (HIGHER priority, applied first) ---
    for pat_spec in domain_patterns:
        raw_regex = pat_spec.get("regex", "")
        if not raw_regex:
            continue
        try:
            compiled = re.compile(raw_regex)
        except re.error:
            logger.warning("Invalid domain attribute pattern: %s", raw_regex)
            continue

        fixed_attr = pat_spec.get("attr_name")
        attr_group = pat_spec.get("attr_group")
        value_group = pat_spec.get("value_group")

        for m in compiled.finditer(original_text):
            # Extract value
            if value_group:
                val = m.group(value_group).strip()
            else:
                # Fallback: try "value" named group, then last group
                try:
                    val = m.group("value").strip()
                except IndexError:
                    groups = [g for g in m.groups() if g is not None]
                    val = groups[-1].strip() if groups else ""

            # Extract attribute name
            if fixed_attr:
                attr = fixed_attr
            elif attr_group:
                attr = m.group(attr_group).strip()
            else:
                try:
                    attr = m.group("attr").strip()
                except IndexError:
                    attr = "参数值"

            attr = attr_aliases.get(attr, attr)

            # Subject: try named group first, then entities in/around match,
            # then preceding text.
            subj = ""
            # 1. Try "subj" / "subject" named group from the regex
            for grp_name in ("subj", "subject"):
                try:
                    candidate = m.group(grp_name)
                    if candidate:
                        subj = candidate.strip()
                        break
                except IndexError:
                    pass
            # 2. Try to match a known entity within the full match span
            if not subj:
                match_text = m.group(0)
                for ent_text in entity_texts:
                    if ent_text in match_text:
                        if len(ent_text) > len(subj):
                            subj = ent_text
            # 3. Look for entities in text preceding the match
            if not subj:
                span_text = original_text[:m.start()].rstrip()
                candidates = []
                for ent_text in entity_texts:
                    pos = span_text.rfind(ent_text)
                    if pos >= 0:
                        distance = m.start() - (pos + len(ent_text))
                        candidates.append((ent_text, -len(ent_text), distance))
                if candidates:
                    candidates.sort(key=lambda c: (c[1], c[2]))
                    subj = candidates[0][0]
            # 4. Fallback: last whitespace-delimited token before the match
            if not subj:
                span_text = original_text[:m.start()].rstrip()
                preceding = span_text.split()[-1] if span_text.split() else ""
                if preceding:
                    subj = preceding

            if subj and val:
                _add_triple(subj, attr, val)

    # --- Generic pattern A: "X的Y是Z" ---
    for m in _ATTR_VALUE_PATTERN_A.finditer(original_text):
        subj = m.group("subject").strip()
        attr = m.group("attr").strip()
        val = m.group("value").strip()
        attr = attr_aliases.get(attr, attr)
        _add_triple(subj, attr, val)

    # Pattern B: "X Y为Z"
    for m in _ATTR_VALUE_PATTERN_B.finditer(original_text):
        subj = m.group("subject").strip()
        attr = m.group("attr").strip()
        val = m.group("value").strip()
        attr = attr_aliases.get(attr, attr)
        _add_triple(subj, attr, val)

    # Pattern C: Bare measurement after a term — only if subject is a known entity
    for m in _ATTR_VALUE_PATTERN_C.finditer(original_text):
        subj = m.group("subject").strip()
        val = m.group("value").strip()
        if subj in entity_texts and _MEASUREMENT_RE.fullmatch(val):
            _add_triple(subj, "参数值", val)

    if new_triples:
        logger.debug("Extracted %d attribute-value triples", len(new_triples))

    return list(relations) + new_triples


# ---------------------------------------------------------------------------
# Rule 4: normalize_predicates
# ---------------------------------------------------------------------------
def normalize_predicates(
    relations: list[Relation],
    domain_dict: Optional[dict[str, str]] = None,
) -> list[Relation]:
    """Canonicalize predicate labels to a standard vocabulary.

    Normalisations applied:
    - Lowercase and strip whitespace.
    - Replace spaces/underscores consistently.
    - Apply domain-specific predicate aliases from ``domain_dict["predicate_map"]``.
    - Map common synonyms (用于_负载 → 用于, etc.).

    Args:
        relations: List of (subject, predicate, object) tuples.
        domain_dict: Optional dict with ``"predicate_map"`` for custom mappings.

    Returns:
        Relations with normalized predicates.
    """
    predicate_map: dict[str, str] = (domain_dict or {}).get("predicate_map", {})

    # Built-in synonym map for common predicate variations
    _synonyms: dict[str, str] = {
        "用于_负载": "用于",
        "用于_场景": "用于",
        "belongs_to": "属于",
        "located_at": "位于",
    }

    normalized: list[Relation] = []
    for subj, pred, obj in relations:
        p = pred.strip().lower()
        p = p.replace(" ", "_")

        # Domain overrides first
        if p in predicate_map:
            p = predicate_map[p]
        elif pred in predicate_map:
            p = predicate_map[pred]
        # Then built-in synonyms
        elif p in _synonyms:
            p = _synonyms[p]

        normalized.append((subj, p, obj))

    return normalized


# ---------------------------------------------------------------------------
# Rule 5: score_spo_quality
# ---------------------------------------------------------------------------
def score_spo_quality(
    entities: list[Entity],
    relations: list[Relation],
) -> list[ScoredRelation]:
    """Score each SPO triple for quality/confidence.

    Scoring heuristics (range 0.0 – 1.0):
    - **Entity length**: Short subject/object texts (< 2 chars) penalised by -0.2.
    - **Predicate specificity**: Generic predicates (co_occur, related_to) penalised by -0.3.
    - **Attribute-value match**: If object matches a measurement pattern, bonus +0.2.
    - **Base score**: 0.7 for every triple.

    Triples scoring below 0.3 are **marked** with the low score but **never deleted**.

    Args:
        entities: Entity list used for cross-referencing.
        relations: Relation list to score.

    Returns:
        List of (subject, predicate, object, quality_score) tuples.
    """
    entity_conf_map: dict[str, float] = {
        text: conf for text, _, conf in entities
    }

    scored: list[ScoredRelation] = []
    for subj, pred, obj in relations:
        score = 0.7  # base score

        # Penalise short entities
        if len(subj) < 2:
            score -= 0.2
        if len(obj) < 2:
            score -= 0.2

        # Penalise low-specificity predicates
        if pred in _LOW_SPECIFICITY_PREDICATES:
            score -= 0.3

        # Bonus for attribute-value match (measurement in object)
        if _MEASUREMENT_RE.fullmatch(obj.strip()):
            score += 0.2

        # Bonus if both subject and object are known entities with confidence
        subj_conf = entity_conf_map.get(subj, 0.0)
        obj_conf = entity_conf_map.get(obj, 0.0)
        if subj_conf > 0.5:
            score += 0.1
        if obj_conf > 0.5:
            score += 0.1

        # Clamp to [0.0, 1.0]
        score = max(0.0, min(1.0, score))

        if score < 0.3:
            logger.debug(
                "Low-quality triple marked (%.2f): (%s, %s, %s)",
                score, subj, pred, obj,
            )

        scored.append((subj, pred, obj, score))

    return scored


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------
def apply_rules(
    entities: list[Entity],
    relations: list[Relation],
    original_text: str,
    domain_dict: Optional[dict[str, str]] = None,
) -> dict:
    """Apply all post-processing rules to NLP output.

    Execution order:
    1. filter_single_char_entities
    2. correct_ner_labels
    3. extract_attribute_value_triples
    4. normalize_predicates
    5. score_spo_quality

    Args:
        entities: Raw NER entities as ``List[(text, type, confidence)]``.
        relations: Raw SPO triples as ``List[(subject, predicate, object)]``.
        original_text: Source text (needed for attribute-value extraction).
        domain_dict: Optional configuration dictionary supporting keys:
            - ``entity_type_map``: dict mapping entity text or type to canonical type.
            - ``entity_whitelist``: list of single-char strings to keep in entities.
            - ``attribute_aliases``: dict mapping attribute names to canonical names.
            - ``attribute_patterns``: list of dicts with ``regex``, optionally
              ``attr_name``, ``attr_group``, ``value_group``.
            - ``predicate_map``: dict mapping predicate strings to canonical forms.

    Returns:
        Dictionary with keys:
        - ``entities``: ``List[(text, type, confidence)]``
        - ``relations``: ``List[(subject, predicate, object, quality_score)]``
        - ``quality_scores``: ``dict[(s,p,o)] → float`` for quick lookup
        - ``raw_predicates``: ``dict[(s,norm_p,o)] → original_p`` audit trail
    """
    domain_dict = domain_dict or {}

    # Normalize relations to 3-tuples (HanLP may produce 4-tuple with deprel)
    normalized_input_relations = []
    for r in relations:
        if len(r) >= 3:
            normalized_input_relations.append((r[0], r[1], r[2]))
    relations = normalized_input_relations

    # Step 1: Filter noise entities (pass whitelist from domain_dict)
    entity_whitelist = set(domain_dict.get("entity_whitelist", []))
    filtered_entities = filter_single_char_entities(entities, whitelist=entity_whitelist)

    # Step 2: Correct NER labels
    corrected_entities = correct_ner_labels(filtered_entities, domain_dict)

    # Step 3: Extract attribute-value triples
    enriched_relations = extract_attribute_value_triples(
        corrected_entities, relations, original_text, domain_dict,
    )

    # Step 4: Normalize predicates
    normalized_relations = normalize_predicates(enriched_relations, domain_dict)

    # Build raw_predicates audit trail: (s, normalized_p, o) → original_p
    raw_predicates: dict[tuple[str, str, str], str] = {}
    for orig, norm in zip(enriched_relations, normalized_relations):
        if orig[1] != norm[1]:
            raw_predicates[(norm[0], norm[1], norm[2])] = orig[1]

    # Step 5: Score SPO quality
    scored_relations = score_spo_quality(corrected_entities, normalized_relations)

    # Filter out self-referencing triples (subject == object)
    scored_relations = [r for r in scored_relations if r[0] != r[2]]

    # Build quality score lookup for quick access
    quality_scores: dict[tuple[str, str, str], float] = {
        (s, p, o): score for s, p, o, score in scored_relations
    }

    return {
        "entities": corrected_entities,
        "relations": scored_relations,
        "quality_scores": quality_scores,
        "raw_predicates": raw_predicates,
    }
