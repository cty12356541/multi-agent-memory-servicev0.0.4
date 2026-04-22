"""
Structured Memory Generator - Complete text to MemCube pipeline.

Integrates:
- HanLP NLP engine
- Semantic chunker
- MemCube model

This module does NOT call any LLM APIs - completely LLM-free.
"""

import json
import logging
import time
import uuid
from pathlib import Path
from typing import Optional

from .hanlp_engine import get_hanlp_engine, HanLPEngine
from .semantic_chunker import SemanticChunker
from .memcube import MemCubeSchema, MemCubeType, create_memcube, classify_mem_type
from memory_service.services.importance_scorer import calculate_importance

logger = logging.getLogger(__name__)

# Optional post-processing rules engine (graceful degradation if unavailable)
try:
    from nlp.post_processing_rules import apply_rules
    _RULES_AVAILABLE = True
except ImportError:
    apply_rules = None
    _RULES_AVAILABLE = False


class StructuredMemoryGenerator:
    POSITIVE_WORDS = [
        "喜欢",
        "满意",
        "优秀",
        "成功",
        "完成",
        "正常",
        "良好",
        "高效",
        "推荐",
        "赞",
        "好",
        "很好",
        "不错",
        "棒",
        "厉害",
        "完美",
        "出色",
        "顺利",
        "开心",
        "高兴",
        "感谢",
        "谢谢",
        "帮助",
        "解决",
        "提升",
        "改进",
        "优化",
        "增加",
        "提高",
        "加强",
        "支持",
        "同意",
        "认可",
        "接受",
        "希望",
        "期待",
        "愉快",
        "舒适",
        "方便",
        "简单",
        "快速",
        "稳定",
        "安全",
        "可靠",
        "清晰",
        "明确",
        "合理",
        "充分",
        "丰富",
    ]

    NEGATIVE_WORDS = [
        "失败",
        "错误",
        "问题",
        "故障",
        "崩溃",
        "异常",
        "超时",
        "拒绝",
        "讨厌",
        "烦",
        "慢",
        "卡",
        "死",
        "挂",
        "掉",
        "无法",
        "不能",
        "不满",
        "差",
        "糟糕",
        "烂",
        "难用",
        "复杂",
        "困难",
        "麻烦",
        "担心",
        "害怕",
        "焦虑",
        "失望",
        "愤怒",
        "抱怨",
        "批评",
        "反对",
        "取消",
        "删除",
        "丢失",
        "损坏",
        "泄露",
        "攻击",
        "风险",
        "威胁",
        "漏洞",
        "缺陷",
        "不足",
        "缺失",
    ]

    FRUSTRATED_WORDS = [
        "太烦了",
        "受不了",
        "无语",
        "气死",
        "烦死了",
        "太差了",
        "浪费时间",
        "怎么又",
        "又挂了",
        "怎么回事",
        "什么破",
        "太难了",
        "搞不定",
    ]

    NEGATION_WORDS = ["不", "没有", "没", "不是", "并非", "从不", "不再", "不太", "不怎么"]

    def __init__(
        self,
        chunk_size: int = 500,
        chunk_overlap: int = 50,
        hanlp_model: str = "bi-lstm-crf",
    ):
        self.hanlp = get_hanlp_engine(hanlp_model)
        self.chunker = SemanticChunker(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        self._domain_dict: Optional[dict] = None
        self._post_processing_enabled: Optional[bool] = None

    def analyze_sentiment(self, text: str) -> str:
        # Check frustrated first (strongest signal)
        for fw in self.FRUSTRATED_WORDS:
            if fw in text:
                return "frustrated"

        # Check for negation + positive word patterns (e.g., "不是好产品" → negative)
        has_negation = any(neg in text for neg in self.NEGATION_WORDS)

        pos_count = 0
        neg_count = 0
        for w in self.POSITIVE_WORDS:
            if w in text:
                # If negation appears within 3 chars before the positive word, flip it
                idx = text.find(w)
                window = text[max(0, idx - 3):idx]
                if any(neg in window for neg in self.NEGATION_WORDS):
                    neg_count += 1
                else:
                    pos_count += 1

        for w in self.NEGATIVE_WORDS:
            if w in text:
                neg_count += 1

        score = (pos_count - neg_count) / max(pos_count + neg_count, 1)

        if score > 0.3:
            return "positive"
        elif score < -0.3:
            return "negative"
        else:
            return "neutral"

    # ------------------------------------------------------------------
    # Post-processing rules helpers
    # ------------------------------------------------------------------

    def _load_domain_dict(self) -> dict:
        """Load and transform domain dictionary for apply_rules()."""
        if self._domain_dict is not None:
            return self._domain_dict

        try:
            config_path = Path(__file__).parent.parent.parent / "configs" / "domain_dictionary.json"
            with open(config_path, "r", encoding="utf-8") as f:
                raw = json.load(f)

            # Flatten terms {name: {type, ...}} → name→type, then merge with entity_type_map
            terms_map = {name: info["type"] for name, info in raw.get("terms", {}).items()}
            explicit_map = raw.get("entity_type_map", {})
            merged_entity_type_map = {**terms_map, **explicit_map}

            self._domain_dict = {
                "entity_type_map": merged_entity_type_map,
                "attribute_patterns": raw.get("attribute_patterns", []),
                "predicate_map": raw.get("predicate_normalization", {}),
                "entity_whitelist": raw.get("entity_whitelist", []),
                "attribute_aliases": raw.get("attribute_aliases", {}),
            }
        except Exception as e:
            logger.warning("Failed to load domain dictionary: %s", e)
            self._domain_dict = {}

        return self._domain_dict

    def _is_post_processing_enabled(self) -> bool:
        """Check if post-processing is enabled in defaults.json."""
        if self._post_processing_enabled is not None:
            return self._post_processing_enabled

        try:
            config_path = Path(__file__).parent.parent.parent / "configs" / "defaults.json"
            with open(config_path, "r", encoding="utf-8") as f:
                config = json.load(f)
            self._post_processing_enabled = config.get("nlp", {}).get("post_processing_enabled", True)
        except Exception:
            self._post_processing_enabled = True

        return self._post_processing_enabled

    def _apply_post_processing(
        self,
        entities: list[tuple],
        relations: list[tuple],
        text: str,
    ) -> tuple[list[tuple], list[tuple], dict, dict]:
        """Apply post-processing rules if enabled and available.

        Returns:
            (entities, relations_3tuples, quality_scores, raw_predicates)
            quality_scores: {"s->p->o": float}
            raw_predicates: {"s->p->o": original_predicate}
        """
        if not _RULES_AVAILABLE or not self._is_post_processing_enabled():
            return entities, relations, {}, {}

        try:
            domain_dict = self._load_domain_dict()
            result = apply_rules(entities, relations, text, domain_dict)

            # Scored relations are (s, p, o, score) — strip score for downstream
            scored_rels = result.get("relations", [])
            clean_relations = [
                (s, p, o) for s, p, o, _ in scored_rels
            ] if scored_rels else []

            # Convert tuple keys to string keys for JSON-safe metadata
            quality_scores = {
                f"{s}->{p}->{o}": sc
                for (s, p, o), sc in result.get("quality_scores", {}).items()
            }
            raw_predicates = {
                f"{s}->{np}->{o}": rp
                for (s, np, o), rp in result.get("raw_predicates", {}).items()
            }

            return result["entities"], clean_relations, quality_scores, raw_predicates
        except Exception:
            logger.warning("Post-processing rules failed, using raw NLP output", exc_info=True)
            return entities, relations, {}, {}

    # ------------------------------------------------------------------
    # Generation methods
    # ------------------------------------------------------------------

    def generate(
        self,
        text: str,
        mem_type: str = "knowledge",
        extract_relations: bool = True,
    ) -> list[MemCubeSchema]:
        if not text:
            return []

        _t0 = time.perf_counter()
        chunks = self.chunker.chunk(text)
        _t_chunk = time.perf_counter()

        doc_id = f"doc_{uuid.uuid4().hex[:12]}"

        # Phase 1: Batch NLP — single GPU call for all chunks
        chunk_texts = [c["text"] for c in chunks]
        nlp_results = self.hanlp.batch_extract_parallel(
            texts=chunk_texts,
            extract_relations=extract_relations,
        )
        _t_gpu = time.perf_counter()

        # Phase 2: Serial post-processing (temporal, sentiment, memcube assembly)
        _t_postproc_total = 0.0
        _t_coref_total = 0.0
        memcubes = []
        for idx, (chunk, nlp) in enumerate(zip(chunks, nlp_results)):
            chunk_text = chunk["text"]
            entities = nlp["entities"]
            relations = nlp["relations"]
            keywords = nlp["keywords"]
            semantic_roles = nlp.get("semantic_roles", [])
            semantic_deps = nlp.get("semantic_deps", [])

            # Apply post-processing rules engine (between NLP output and MemCube assembly)
            _tp0 = time.perf_counter()
            entities, relations, quality_scores, raw_predicates = self._apply_post_processing(
                entities, relations, chunk_text
            )

            temporal = self._extract_temporal(chunk_text)
            sentiment = self.analyze_sentiment(chunk_text)

            # Enrich relations with SRL-based high-quality triples
            srl_relations = self._srl_to_relations(semantic_roles, entities)

            memcube = create_memcube(
                text=chunk_text,
                mem_type=classify_mem_type(chunk_text, entities, relations),
                entities=entities,
                relations=relations,
                keywords=[k for k, _ in keywords],
                temporal=temporal,
                emotional=sentiment,
                sensitivity="auto",
            )

            # Add SRL semantic roles to content
            memcube.content.semantic_roles = [
                f"{pred}({role}:{arg})" for pred, role, arg in semantic_roles
            ]

            # Merge SRL-derived relations into MemCube (higher quality than dep-path)
            for subj, pred, obj in srl_relations:
                memcube.add_relation(subj, pred, obj)
            _tp1 = time.perf_counter()
            _t_postproc_total += (_tp1 - _tp0)

            # Coreference resolution: replace pronouns in relations
            _tc0 = time.perf_counter()
            self._resolve_pronouns_in_memcube(memcube)
            _tc1 = time.perf_counter()
            _t_coref_total += (_tc1 - _tc0)

            memcube.nlp_metadata = {
                "entities": [e[0] for e in entities],
                "entity_types": {e[0]: e[1] for e in entities},
                "keywords": [k[0] for k in keywords],
                "intent": None,
                "parent_doc_id": doc_id,
                "chunk_index": idx,
                "total_chunks": len(chunks),
                "semantic_roles": [
                    {"predicate": p, "role": r, "argument": a}
                    for p, r, a in semantic_roles
                ],
                "raw_predicates": raw_predicates,
                "quality_scores": quality_scores,
            }

            # Calculate importance score
            content_dict = {
                "original_text": chunk_text,
                "entities": [e[0] for e in entities] if entities else [],
                "entity_types": {e[0]: e[1] for e in entities} if entities else {},
                "relations": [r for r in (relations or [])],
                "temporal": temporal,
                "emotional": sentiment,
                "keywords": [k for k, _ in keywords] if keywords else [],
                "type": memcube.type,
            }
            memcube.nlp_metadata["importance_score"] = calculate_importance(content_dict)

            memcubes.append(memcube)

        _t_postproc_done = time.perf_counter()

        _t_summary = 0.0
        try:
            from memory_service.services.hierarchical_summarizer import HierarchicalSummarizer
            _ts0 = time.perf_counter()
            summarizer = HierarchicalSummarizer()
            summary = summarizer.generate_hierarchical_summary(text, [c["text"] for c in chunks])
            _ts1 = time.perf_counter()
            _t_summary = _ts1 - _ts0
            memcubes[0].nlp_metadata["doc_summary"] = summary.doc_summary
            for i, mc in enumerate(memcubes):
                if i < len(summary.chunk_summaries):
                    mc.nlp_metadata["chunk_summary"] = summary.chunk_summaries[i]
        except Exception:
            logger.warning("Failed to generate hierarchical summary", exc_info=True)

        _t_end = time.perf_counter()
        logger.info(
            "[PROFILE generate] total=%.1fms chunk=%.1fms gpu_nlp=%.1fms "
            "postproc=%.1fms(coref=%.1fms) summary=%.1fms chunks=%d",
            (_t_end - _t0) * 1000,
            (_t_chunk - _t0) * 1000,
            (_t_gpu - _t_chunk) * 1000,
            _t_postproc_total * 1000,
            _t_coref_total * 1000,
            _t_summary * 1000,
            len(chunks),
        )
        return memcubes

    def generate_single(
        self,
        text: str,
        mem_type: str = "knowledge",
    ) -> Optional[MemCubeSchema]:
        if not text:
            return None

        # Use batch API for consistency (delegates to _extract_single for N=1)
        nlp_result = self.hanlp.batch_extract_parallel([text], extract_relations=True)[0]
        entities = nlp_result.get("entities", [])
        relations = nlp_result.get("relations", [])
        keywords = nlp_result.get("keywords", [])
        semantic_roles = nlp_result.get("semantic_roles", [])
        semantic_deps = nlp_result.get("semantic_deps", [])

        # Apply post-processing rules engine (between NLP output and MemCube assembly)
        entities, relations, quality_scores, raw_predicates = self._apply_post_processing(
            entities, relations, text
        )

        temporal = self._extract_temporal(text)
        sentiment = self.analyze_sentiment(text)

        # Enrich relations with SRL-based high-quality triples
        srl_relations = self._srl_to_relations(semantic_roles, entities)

        memcube = create_memcube(
            text=text,
            mem_type=classify_mem_type(text, entities, relations),
            entities=entities,
            relations=relations,
            keywords=[k for k, _ in keywords],
            temporal=temporal,
            emotional=sentiment,
            sensitivity="auto",
        )

        # Add SRL semantic roles to content
        memcube.content.semantic_roles = [
            f"{pred}({role}:{arg})" for pred, role, arg in semantic_roles
        ]

        # Merge SRL-derived relations into MemCube
        for subj, pred, obj in srl_relations:
            memcube.add_relation(subj, pred, obj)

        # Coreference resolution: replace pronouns in relations
        self._resolve_pronouns_in_memcube(memcube)

        memcube.nlp_metadata = {
            "entities": [e[0] for e in entities],
            "entity_types": {e[0]: e[1] for e in entities},
            "keywords": [k[0] for k in keywords],
            "intent": None,
            "semantic_roles": [
                {"predicate": p, "role": r, "argument": a}
                for p, r, a in semantic_roles
            ],
            "raw_predicates": raw_predicates,
            "quality_scores": quality_scores,
        }

        # Calculate importance score
        content_dict = {
            "original_text": text,
            "entities": [e[0] for e in entities] if entities else [],
            "entity_types": {e[0]: e[1] for e in entities} if entities else {},
            "relations": [r for r in (relations or [])],
            "temporal": temporal,
            "emotional": sentiment,
            "keywords": [k for k, _ in keywords] if keywords else [],
            "type": memcube.type,
        }
        memcube.nlp_metadata["importance_score"] = calculate_importance(content_dict)

        return memcube

    def update_memcube(self, memcube: MemCubeSchema, new_text: str) -> MemCubeSchema:
        # Use batch API for consistency (delegates to _extract_single for N=1)
        nlp_result = self.hanlp.batch_extract_parallel([new_text], extract_relations=False)[0]
        entities = nlp_result.get("entities", [])
        keywords = nlp_result.get("keywords", [])

        for entity, etype, conf in entities:
            if entity not in memcube.content.entities:
                memcube.content.entities.append(entity)
            if entity not in memcube.content.entity_types:
                memcube.content.entity_types[entity] = etype

        for kw, score in keywords:
            if kw not in memcube.content.keywords:
                memcube.content.keywords.append(kw)

        temporal = self._extract_temporal(new_text)
        if temporal:
            memcube.content.temporal = temporal

        return memcube

    @staticmethod
    def _srl_to_relations(
        semantic_roles: list[tuple[str, str, str]],
        entities: list[tuple[str, str, float]],
    ) -> list[tuple[str, str, str]]:
        """Convert SRL predicate-argument structures to entity-level relations.

        Strategy: If an ARG0 (agent) and ARG1 (patient/theme) exist for
        the same predicate, and both can be resolved to NER entities,
        emit a (subject, predicate, object) triple.
        """
        if not semantic_roles:
            return []

        entity_names = {e[0] for e in entities}

        # Group roles by predicate
        pred_frames: dict[str, dict[str, str]] = {}
        for predicate, role_label, argument in semantic_roles:
            pred_frames.setdefault(predicate, {})
            pred_frames[predicate][role_label] = argument

        relations = []
        for predicate, roles in pred_frames.items():
            arg0 = roles.get("ARG0", "")
            arg1 = roles.get("ARG1", "")
            if not arg0 or not arg1:
                continue
            # Only emit if at least one endpoint is a known entity
            arg0_is_entity = arg0 in entity_names or any(arg0 in e for e in entity_names)
            arg1_is_entity = arg1 in entity_names or any(arg1 in e for e in entity_names)
            if arg0_is_entity or arg1_is_entity:
                # Resolve to closest entity
                resolved_arg0 = arg0
                resolved_arg1 = arg1
                for ent in entity_names:
                    if arg0 in ent or ent in arg0:
                        resolved_arg0 = ent
                        break
                for ent in entity_names:
                    if arg1 in ent or ent in arg1:
                        resolved_arg1 = ent
                        break
                relations.append((resolved_arg0, predicate, resolved_arg1))

        return relations

    def _resolve_pronouns_in_memcube(self, memcube: MemCubeSchema) -> None:
        """Run coreference resolution and replace pronouns in relations."""
        text = memcube.content.original_text
        entities = [
            (e, memcube.content.entity_types.get(e, "UNKNOWN"))
            for e in memcube.content.entities
        ]
        if not entities:
            return

        try:
            resolutions = self.hanlp.resolve_coreferences(text, entities)
        except Exception:
            return

        if not resolutions:
            return

        # Build pronoun → entity mapping
        pronoun_map = {pronoun: entity for pronoun, entity in resolutions}

        # Replace pronouns in relations
        new_relations = []
        for rel_str in memcube.content.relations:
            parts = rel_str.split("->")
            if len(parts) != 3:
                new_relations.append(rel_str)
                continue
            subj, pred, obj = parts
            subj = pronoun_map.get(subj, subj)
            obj = pronoun_map.get(obj, obj)
            new_rel = f"{subj}->{pred}->{obj}"
            if new_rel not in new_relations:
                new_relations.append(new_rel)

        memcube.content.relations = new_relations

    def _extract_temporal(self, text: str) -> Optional[str]:
        import re

        patterns = [
            r"(\d{4})[年/-](\d{1,2})[月/-]?(\d{1,2})?",
            r"(\d{4})[年/-]Q([1-4])",
            r"(\d{4})年",
            r"(上|这|下)(周|月|年)",
            r"(昨天|今天|明天|前天|后天)",
            r"(\d{1,2})[时分]钟",
        ]

        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                return match.group(0)

        return None
