"""Pure adapter functions converting MemCube data to store-specific formats."""

from typing import Any

from nlp.memcube import MemCubeSchema
from memory_service.stores.mid_term.postgres_log_store import MidTermLogEvent
from memory_service.stores.long_term_relational.postgres_fact_store import Fact


def parse_relation_string(rel_str: str) -> tuple[str, str, str]:
    """Parse 'A->B->C' relation string into (subject, predicate, object)."""
    if not rel_str:
        return ("", "", "")
    parts = rel_str.split("->")
    if len(parts) != 3 or not all(parts):
        return ("", "", "")
    return (parts[0], parts[1], parts[2])


def memcube_to_log_event(memcube: MemCubeSchema, metadata: dict) -> MidTermLogEvent:
    """Convert MemCube to a MidTermLogEvent for postgres log store."""
    return MidTermLogEvent(
        event_id=memcube.mem_id,
        task_id=metadata.get("task_id", ""),
        agent_id=metadata.get("agent_id", ""),
        event_type=f"memcube_{memcube.type}",
        content=memcube.content.original_text,
        metadata={
            "namespace": metadata.get("namespace", ""),
            "memcube_type": memcube.type,
            "entities": memcube.content.entities,
            "entity_types": memcube.content.entity_types,
            "relations": memcube.content.relations,
            "keywords": memcube.content.keywords,
            "semantic_roles": memcube.content.semantic_roles,
            "sensitivity": memcube.sensitivity,
            "emotional": memcube.content.emotional,
            "temporal": memcube.content.temporal,
            "importance_score": (memcube.nlp_metadata or {}).get("importance_score"),
            "doc_summary": (memcube.nlp_metadata or {}).get("doc_summary"),
            "parent_doc_id": (memcube.nlp_metadata or {}).get("parent_doc_id"),
        },
    )


def memcube_to_facts(memcube: MemCubeSchema, metadata: dict) -> list[Fact]:
    """Convert MemCube relations to a list of Fact objects."""
    namespace = metadata.get("namespace", "")
    agent_id = metadata.get("agent_id", "")
    raw_predicates = (memcube.nlp_metadata or {}).get("raw_predicates", {})
    quality_scores = (memcube.nlp_metadata or {}).get("quality_scores", {})

    facts: list[Fact] = []
    for i, rel_str in enumerate(memcube.content.relations):
        subject, predicate, obj = parse_relation_string(rel_str)
        if not subject:
            continue

        fact_metadata = {}
        raw_pred = raw_predicates.get(rel_str)
        if raw_pred:
            fact_metadata["raw_predicate"] = raw_pred
        quality = quality_scores.get(rel_str)
        if quality is not None:
            fact_metadata["quality_score"] = quality

        facts.append(Fact(
            fact_id=f"fact_{memcube.mem_id}_{i}",
            subject=subject,
            predicate=predicate,
            object=obj,
            namespace=namespace,
            agent_id=agent_id,
            metadata=fact_metadata if fact_metadata else None,
        ))
    return facts


def memcube_to_neo4j_data(memcube: MemCubeSchema, metadata: dict) -> tuple[list[dict], list[dict]]:
    """Convert MemCube to (nodes, relationships) dicts for Neo4j store.

    Only emits relationships where both subject and object are known
    entities in the MemCube (or can be fuzzy-resolved to one).

    Uses corrected entity types from MemCube.entity_types (post-processed)
    and normalized predicates from MemCube relations.
    """
    namespace = metadata.get("namespace", "")
    agent_id = metadata.get("agent_id", "")
    raw_predicates = (memcube.nlp_metadata or {}).get("raw_predicates", {})
    quality_scores = (memcube.nlp_metadata or {}).get("quality_scores", {})

    entity_set = set(memcube.content.entities)

    nodes = [
        {
            "name": entity,
            "type": memcube.content.entity_types.get(entity, "UNKNOWN"),
            "namespace": namespace,
            "agent_id": agent_id,
        }
        for entity in memcube.content.entities
    ]

    def _resolve_to_entity(term: str) -> str | None:
        """Try to resolve a term to a known entity."""
        if term in entity_set:
            return term
        # Fuzzy: term is a substring of an entity
        for ent in entity_set:
            if term in ent:
                return ent
        return None

    relationships = []
    for rel_str in memcube.content.relations:
        subject, predicate, obj = parse_relation_string(rel_str)
        if not subject:
            continue
        s_resolved = _resolve_to_entity(subject)
        o_resolved = _resolve_to_entity(obj)
        if not s_resolved or not o_resolved:
            continue
        rel_data = {
            "subject": s_resolved,
            "predicate": predicate,
            "object": o_resolved,
            "namespace": namespace,
            "agent_id": agent_id,
            "mem_id": memcube.mem_id,
        }
        # Attach raw_predicate audit trail if predicate was normalized
        raw_pred = raw_predicates.get(rel_str)
        if raw_pred:
            rel_data["raw_predicate"] = raw_pred
        # Attach quality score if available
        quality = quality_scores.get(rel_str)
        if quality is not None:
            rel_data["quality_score"] = quality
        relationships.append(rel_data)
    return (nodes, relationships)


def memcube_to_qdrant_metadata(memcube: MemCubeSchema, metadata: dict) -> dict[str, Any]:
    """Convert MemCube to metadata dict for Qdrant vector store."""
    return {
        "mem_id": memcube.mem_id,
        "type": memcube.type,
        "original_text": memcube.content.original_text,
        "entities": memcube.content.entities,
        "entity_types": memcube.content.entity_types,
        "keywords": memcube.content.keywords,
        "semantic_roles": memcube.content.semantic_roles,
        "emotional": memcube.content.emotional,
        "temporal": memcube.content.temporal,
        "importance_score": (memcube.nlp_metadata or {}).get("importance_score"),
        "namespace": metadata.get("namespace", ""),
        "agent_id": metadata.get("agent_id", ""),
    }


def memcube_to_redis_data(memcube: MemCubeSchema, metadata: dict) -> dict[str, Any]:
    """Convert MemCube to dict for Redis cache storage."""
    return {
        "mem_id": memcube.mem_id,
        "type": memcube.type,
        "content": memcube.content.original_text,
        "entities": memcube.content.entities,
        "entity_types": memcube.content.entity_types,
        "keywords": memcube.content.keywords,
        "emotional": memcube.content.emotional,
        "temporal": memcube.content.temporal,
        "sensitivity": memcube.sensitivity,
    }
