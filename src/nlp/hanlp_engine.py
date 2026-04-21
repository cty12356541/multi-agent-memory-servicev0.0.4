"""
HanLP Engine - High-precision NLP wrapper for memory service.

Uses ELECTRA_SMALL multitask model for:
- Tokenization and PoS tagging
- Named Entity Recognition (NER)
- Dependency parsing
- Relation extraction (via dependency parsing)
- Keyword extraction (jieba TF-IDF fallback)
- Coreference resolution
- Custom entity dictionary
- Batch processing

This module does NOT call any LLM APIs - completely LLM-free.
"""

import logging
from typing import Optional

import hanlp
import jieba
import jieba.analyse

logger = logging.getLogger(__name__)

DEPREL_MAP = {
    "nsubj": "agent",
    "dobj": "patient",
    "nmod": "belongs_to",
    "advmod": "modifies",
    "nummod": "quantity",
    "amod": "modifies",
    "case": "located_at",
    "conj": "related_to",
    "compound": "part_of",
}

TYPE_MAP = {
    "PERSON": "PERSON",
    "PER": "PERSON",
    "LOCATION": "LOCATION",
    "LOC": "LOCATION",
    "ORGANIZATION": "ORGANIZATION",
    "ORG": "ORGANIZATION",
    "DATE": "DATE",
    "EVENT": "EVENT",
    "PRODUCT": "PRODUCT",
    "TECHNOLOGY": "TECHNOLOGY",
    "ROLE": "ROLE",
    "TITLE": "ROLE",
}

PRONOUN_MALE = {"他", "他们"}
PRONOUN_FEMALE = {"她", "她们"}
PRONOUN_IT = {"它", "它们"}
PRONOUN_OTHER = {"其"}
PRONOUN_PLACE = {"那里", "这里", "那儿", "这儿"}
ALL_PRONOUNS = PRONOUN_MALE | PRONOUN_FEMALE | PRONOUN_IT | PRONOUN_OTHER | PRONOUN_PLACE


class HanLPEngine:
    """
    HanLP NLP Engine wrapper using multitask model.

    Uses CLOSE_TOK_POS_NER_SRL_DEP_SDP_CON_ELECTRA_SMALL_ZH for
    joint tokenization, NER, and dependency parsing.
    """

    MODEL_MTL = "electra-small-mtl"

    def __init__(self, model: str = MODEL_MTL):
        self.model = model
        self._mtl: Optional[any] = None
        self._loaded = False
        self._custom_entities: dict[str, str] = {}

    def load(self) -> None:
        """
        Load HanLP multitask model (lazy loading).
        """
        if self._loaded:
            return

        logger.info(f"Loading HanLP model: {self.model}")

        try:
            self._mtl = hanlp.load(
                hanlp.pretrained.mtl.CLOSE_TOK_POS_NER_SRL_DEP_SDP_CON_ELECTRA_SMALL_ZH
            )
            self._loaded = True
            logger.info(f"HanLP model loaded successfully: {self.model}")

        except Exception as e:
            logger.error(f"Failed to load HanLP model: {e}")
            raise

    def tokenize(self, text: str) -> list[tuple[str, str]]:
        """
        Tokenize text.

        Args:
            text: Input Chinese text

        Returns:
            List of (word, generic_pos) tuples
        """
        if not self._loaded:
            self.load()

        try:
            result = self._mtl(text, tasks="tok")
            tok_key = [k for k in result.keys() if k.startswith("tok")][0]
            tokens = result[tok_key]
            return [(w, "n") for w in tokens]
        except Exception as e:
            logger.error(f"Tokenization failed: {e}")
            return []

    def _compute_confidence(self, entity_text: str, entity_type: str) -> float:
        length = len(entity_text)
        if length <= 1:
            base = 0.6
        elif length <= 3:
            base = 0.8
        else:
            base = 0.9
        if entity_type in ("PERSON", "LOCATION", "ORGANIZATION"):
            base = max(base, 0.85)
        return base

    def extract_entities(
        self,
        text: str,
        types: Optional[list[str]] = None
    ) -> list[tuple[str, str, float]]:
        """
        Extract named entities using multitask NER.

        Args:
            text: Input text
            types: Filter by entity types (PERSON, LOCATION, ORGANIZATION, etc.)

        Returns:
            List of (entity, unified_type, confidence) tuples
        """
        if not self._loaded:
            self.load()

        try:
            result = self._mtl(text, tasks="ner")
            ner_key = [k for k in result.keys() if k.startswith("ner")][0]
            ner_output = result[ner_key]

            entities = []
            for item in ner_output:
                if isinstance(item, tuple) and len(item) >= 2:
                    entity_text = item[0]
                    raw_type = item[1]
                    unified_type = TYPE_MAP.get(raw_type, raw_type)
                    confidence = self._compute_confidence(entity_text, unified_type)
                    entities.append((entity_text, unified_type, confidence))

            if types:
                normalized_types = set()
                for t in types:
                    normalized_types.add(TYPE_MAP.get(t, t))
                entities = [
                    (e, et, c)
                    for e, et, c in entities
                    if et in normalized_types
                ]

            for word, entity_type in self._custom_entities.items():
                if word in text:
                    already_found = any(e == word for e, _, _ in entities)
                    if not already_found:
                        entities.append((word, entity_type, 0.7))

            return entities

        except Exception as e:
            logger.error(f"Entity extraction failed: {e}")
            return []

    def parse_dependencies(self, text: str) -> list[tuple[str, str, str]]:
        """
        Parse dependency relations.

        Args:
            text: Input text

        Returns:
            List of (head, relation, dependent) triplets
        """
        if not self._loaded:
            self.load()

        try:
            result = self._mtl(text, tasks="dep")
            tok_key = [k for k in result.keys() if k.startswith("tok")][0]
            dep_key = [k for k in result.keys() if k.startswith("dep")][0]

            words = result[tok_key]
            deps = result[dep_key]

            dependencies = []
            for idx, (head_idx, deprel) in enumerate(deps):
                if head_idx == 0:
                    head_word = "ROOT"
                elif 0 < head_idx <= len(words):
                    head_word = words[head_idx - 1]
                else:
                    head_word = "ROOT"
                dependencies.append((head_word, deprel, words[idx]))

            return dependencies

        except Exception as e:
            logger.error(f"Dependency parsing failed: {e}")
            return []

    def extract_relations(self, text: str) -> list[tuple[str, str, str, str]]:
        """
        Extract relation triplets from dependency parsing.

        Args:
            text: Input text with multiple entities

        Returns:
            List of (subject, semantic_relation, object, deprel) tuples
        """
        if not self._loaded:
            self.load()

        try:
            result = self._mtl(text, tasks=["tok", "ner", "dep"])
            tok_key = [k for k in result.keys() if k.startswith("tok")][0]
            ner_key = [k for k in result.keys() if k.startswith("ner")][0]
            dep_key = [k for k in result.keys() if k.startswith("dep")][0]

            words = result[tok_key]
            ner_output = result[ner_key]
            deps = result[dep_key]

            ner_entities = {}
            for item in ner_output:
                if isinstance(item, tuple) and len(item) >= 2:
                    ner_entities[item[0]] = TYPE_MAP.get(item[1], item[1])

            def _resolve(word: str) -> str:
                if word in ner_entities:
                    return word
                for ent in ner_entities:
                    if word in ent:
                        return ent
                return word

            relations = []
            for idx, (head_idx, deprel) in enumerate(deps):
                if deprel not in DEPREL_MAP:
                    continue
                dependent = words[idx]
                if head_idx <= 0 or head_idx > len(words):
                    continue
                head = words[head_idx - 1]
                semantic_rel = DEPREL_MAP[deprel]

                if deprel == "nsubj":
                    subject = _resolve(dependent)
                    obj = _resolve(head)
                    relations.append((subject, semantic_rel, obj, deprel))
                elif deprel == "dobj":
                    subject = _resolve(head)
                    obj = _resolve(dependent)
                    relations.append((subject, semantic_rel, obj, deprel))
                else:
                    head_resolved = _resolve(head)
                    dep_resolved = _resolve(dependent)
                    relations.append((head_resolved, semantic_rel, dep_resolved, deprel))

            return relations

        except Exception as e:
            logger.error(f"Relation extraction failed: {e}")
            return []

    def resolve_coreferences(
        self,
        text: str,
        context_entities: list[tuple[str, str]]
    ) -> list[tuple[str, str]]:
        """
        Resolve pronouns to entities based on context.

        Args:
            text: Input text
            context_entities: Previously identified entities as [(entity, type), ...]

        Returns:
            List of (pronoun, resolved_entity) tuples
        """
        if not self._loaded:
            self.load()

        try:
            result = self._mtl(text, tasks=["tok", "dep"])
            tok_key = [k for k in result.keys() if k.startswith("tok")][0]
            dep_key = [k for k in result.keys() if k.startswith("dep")][0]
            words = result[tok_key]
            deps = result[dep_key]

            has_nsubj = any(deprel == "nsubj" for _, deprel in deps)

            resolutions = []
            for word in words:
                if word not in ALL_PRONOUNS:
                    continue
                resolved = self._match_pronoun(word, context_entities)
                if resolved:
                    resolutions.append((word, resolved))

            if not has_nsubj:
                last_person = None
                for entity, etype in reversed(context_entities):
                    if etype == "PERSON":
                        last_person = entity
                        break
                if last_person:
                    resolutions.append(("∅", last_person))

            return resolutions

        except Exception as e:
            logger.error(f"Coreference resolution failed: {e}")
            return []

    def _match_pronoun(
        self,
        pronoun: str,
        context_entities: list[tuple[str, str]]
    ) -> Optional[str]:
        candidates = []
        if pronoun in PRONOUN_MALE:
            candidates = [e for e, t in context_entities if t == "PERSON"]
        elif pronoun in PRONOUN_FEMALE:
            candidates = [e for e, t in context_entities if t == "PERSON"]
        elif pronoun in PRONOUN_IT:
            candidates = [e for e, t in context_entities if t in ("ORGANIZATION", "PRODUCT", "TECHNOLOGY")]
        elif pronoun in PRONOUN_PLACE:
            candidates = [e for e, t in context_entities if t == "LOCATION"]
        elif pronoun in PRONOUN_OTHER:
            candidates = [e for e, t in context_entities]

        if candidates:
            return candidates[-1]
        return None

    def add_custom_entities(self, word_list: list[str], entity_type: str) -> None:
        for word in word_list:
            jieba.add_word(word)
            self._custom_entities[word] = entity_type

    def batch_extract(self, texts: list[str]) -> list[dict]:
        results = []
        for text in texts:
            try:
                entities = self.extract_entities(text)
                relations = self.extract_relations(text)
                keywords = self.extract_keywords(text)
                results.append({
                    "entities": entities,
                    "relations": relations,
                    "keywords": keywords,
                })
            except Exception as e:
                logger.error(f"Batch extraction failed for text '{text[:50]}': {e}")
                results.append({
                    "entities": [],
                    "relations": [],
                    "keywords": [],
                })
        return results

    def extract_keywords(
        self,
        text: str,
        top_k: int = 10
    ) -> list[tuple[str, float]]:
        """
        Extract keywords using jieba TF-IDF.

        Args:
            text: Input text
            top_k: Number of keywords to return

        Returns:
            List of (keyword, score) tuples
        """
        return self._extract_keywords_fallback(text, top_k)

    def _extract_keywords_fallback(self, text: str, top_k: int) -> list[tuple[str, float]]:
        try:
            keywords = jieba.analyse.extract_tags(text, topK=top_k, withWeight=True)
            return [(word, float(score)) for word, score in keywords]
        except Exception as e:
            logger.error(f"Keyword extraction failed: {e}")
            return []

    def is_loaded(self) -> bool:
        return self._loaded


_engine: Optional[HanLPEngine] = None


def get_hanlp_engine(model: str = "electra-small-mtl") -> HanLPEngine:
    global _engine

    if _engine is None:
        _engine = HanLPEngine(model)
        _engine.load()

    return _engine
