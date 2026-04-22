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
from typing import Optional, TYPE_CHECKING, Any

import hanlp
import jieba
import jieba.analyse

if TYPE_CHECKING:
    from memory_service.core.config import NLPConfig

logger = logging.getLogger(__name__)

DEPREL_MAP = {
    "nsubj": "agent",
    "nsubjpass": "patient",
    "dobj": "patient",
    "iobj": "recipient",
    "nmod": "belongs_to",
    "nmod:assmod": "belongs_to",
    "advmod": "modifies",
    "nummod": "quantity",
    "amod": "modifies",
    "case": "located_at",
    "conj": "related_to",
    "compound": "part_of",
    "nn": "part_of",
    "assmod": "belongs_to",
    "assm": "belongs_to",
    "attr": "describes",
    "top": "topic_of",
    "pobj": "located_at",
    "prep": "via",
    "root": "root",
    "dep": "depends_on",
    "mark": "subordinate",
    "cc": "coordinated",
    "xsubj": "agent",
    "relcl": "modifies",
    "acl": "modifies",
    "ccomp": "complement",
    "xcomp": "complement",
    "appos": "alias_of",
    "nummod:entity": "quantity",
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

    Uses configurable ELECTRA model for joint tokenization, NER, and dependency parsing.
    """

    MODEL_MTL = "electra-small-mtl"

    # Model name to hanlp pretrained constant mapping
    MODEL_MAP = {
        "ELECTRA_SMALL_ZH": hanlp.pretrained.mtl.CLOSE_TOK_POS_NER_SRL_DEP_SDP_CON_ELECTRA_SMALL_ZH,
        "ELECTRA_BASE_ZH": hanlp.pretrained.mtl.CLOSE_TOK_POS_NER_SRL_DEP_SDP_CON_ELECTRA_BASE_ZH,
    }

    def __init__(self, model: str = MODEL_MTL):
        self.model = model
        self._mtl: Optional[Any] = None
        self._loaded = False
        self._custom_entities: dict[str, str] = {}
        self._domain_dictionary_path = "configs/domain_dictionary.json"

    def _detect_device(self) -> int:
        """Detect best compute device: 0 for CUDA GPU, -1 for CPU."""
        try:
            import torch

            if torch.cuda.is_available():
                name = torch.cuda.get_device_name(0)
                vram = torch.cuda.get_device_properties(0).total_memory / 1024**3
                logger.info("CUDA GPU detected: %s (%.1f GB VRAM)", name, vram)
                return 0
        except Exception:
            pass
        logger.info("No CUDA GPU detected, using CPU")
        return -1

    def load(self, nlp_config: Optional["NLPConfig"] = None) -> None:
        """
        Load HanLP multitask model (lazy loading).
        Auto-detects CUDA GPU and uses it when available.

        Args:
            nlp_config: Optional NLP configuration. When provided,
                device, batch_size, and model_name are read from it instead of
                using auto-detection / hardcoded defaults.
        """
        if self._loaded:
            return

        # Determine model name from config
        model_name = "ELECTRA_SMALL_ZH"
        if nlp_config and hasattr(nlp_config, 'model_name') and nlp_config.model_name:
            model_name = nlp_config.model_name
            logger.info(f"Using NLP config model_name: {model_name}")

        logger.info(f"Loading HanLP model: {self.model}")

        try:
            # Determine device: config override > auto-detect
            if nlp_config and nlp_config.device != "auto":
                device_str = nlp_config.device
                if device_str.startswith("cuda:"):
                    device = int(device_str.split(":")[1])
                elif device_str == "cpu":
                    device = -1
                else:
                    device = self._detect_device()
                logger.info(f"NLP config device override: {device_str}")
            else:
                device = self._detect_device()

            # Determine batch_size: config > default 64
            batch_size = nlp_config.batch_size if nlp_config else 64

            # Get model constant from map
            if model_name not in self.MODEL_MAP:
                logger.warning(f"Unknown model_name '{model_name}', falling back to ELECTRA_SMALL_ZH")
                model_name = "ELECTRA_SMALL_ZH"

            model_constant = self.MODEL_MAP[model_name]

            # Try loading requested model with VRAM fallback
            try:
                self._mtl = hanlp.load(model_constant)
                logger.info(f"Successfully loaded HanLP model: {model_name}")
            except Exception as load_error:
                # Check if fallback is enabled
                if nlp_config and hasattr(nlp_config, 'model_fallback') and nlp_config.model_fallback and model_name != "ELECTRA_SMALL_ZH":
                    logger.warning(f"Failed to load {model_name}, falling back to ELECTRA_SMALL_ZH: {load_error}")
                    model_name = "ELECTRA_SMALL_ZH"
                    model_constant = self.MODEL_MAP[model_name]
                    self._mtl = hanlp.load(model_constant)
                    logger.info(f"Successfully loaded fallback HanLP model: {model_name}")
                else:
                    raise
            # Move model to GPU if available
            if device >= 0:
                try:
                    import torch

                    self._mtl.to(torch.device("cuda", device))

                    # Check VRAM usage after loading model
                    vram_allocated_mb = torch.cuda.memory_allocated(device) / (1024 * 1024)
                    logger.info(f"HanLP model moved to CUDA device:{device}, VRAM allocated: {vram_allocated_mb:.1f} MB")

                    # Check VRAM limit and fallback if enabled
                    if (nlp_config and hasattr(nlp_config, 'vram_limit_mb') and
                        nlp_config.vram_limit_mb and vram_allocated_mb > nlp_config.vram_limit_mb):
                        if nlp_config.model_fallback and model_name != "ELECTRA_SMALL_ZH":
                            logger.warning(
                                f"VRAM usage ({vram_allocated_mb:.1f} MB) exceeds limit ({nlp_config.vram_limit_mb} MB), "
                                f"falling back to ELECTRA_SMALL_ZH"
                            )
                            # Free current model
                            del self._mtl
                            torch.cuda.empty_cache()
                            # Load smaller model
                            model_name = "ELECTRA_SMALL_ZH"
                            model_constant = self.MODEL_MAP[model_name]
                            self._mtl = hanlp.load(model_constant)
                            self._mtl.to(torch.device("cuda", device))
                            vram_allocated_mb = torch.cuda.memory_allocated(device) / (1024 * 1024)
                            logger.info(f"Loaded fallback model {model_name}, VRAM allocated: {vram_allocated_mb:.1f} MB")
                        else:
                            logger.warning(
                                f"VRAM usage ({vram_allocated_mb:.1f} MB) exceeds limit ({nlp_config.vram_limit_mb} MB), "
                                "continuing with current model (fallback disabled)"
                            )

                    logger.info(f"HanLP model moved to CUDA device:{device}")
                except Exception as e:
                    logger.warning(f"Failed to move model to GPU, staying on CPU: {e}")
            # 设置批处理大小
            if hasattr(self._mtl, "tasks") and self._mtl.tasks:
                for task in self._mtl.tasks.values():
                    if hasattr(task, "sampler_builder"):
                        task.sampler_builder.batch_size = batch_size

            self._loaded = True
            device_str = f"cuda:{device}" if device >= 0 else "cpu"
            logger.info(
                "HanLP model loaded successfully: %s (device=%s, batch_size=%s)",
                model_name, device_str, batch_size
            )

            # Auto-load domain dictionary after model initialization
            self._load_domain_dictionary()

        except Exception as e:
            logger.error(f"Failed to load HanLP model: {e}")
            raise

    def tokenize(self, text: str) -> list[tuple[str, str]]:
        """
        Tokenize text with POS tagging.

        Args:
            text: Input Chinese text

        Returns:
            List of (word, pos_tag) tuples using HanLP CTB tagset.
            Common verb tags: VV, VC, VE, VA, VCD, VSB, VRD, VPT
            Common noun tags: NN, NR, NT
        """
        if not self._loaded:
            self.load()

        try:
            result = self._mtl(text, tasks=["tok", "pos"])
            tok_key = [k for k in result.keys() if k.startswith("tok")][0]
            pos_key = [k for k in result.keys() if k.startswith("pos")][0]
            tokens = result[tok_key]
            pos_tags = result[pos_key]
            return list(zip(tokens, pos_tags))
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
        self, text: str, types: Optional[list[str]] = None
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
                entities = [(e, et, c) for e, et, c in entities if et in normalized_types]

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

            return self._parse_relations_from_results(words, ner_output, deps)

        except Exception as e:
            logger.error(f"Relation extraction failed: {e}")
            return []

    def extract_semantic_roles(self, text: str) -> list[tuple[str, str, str]]:
        """
        Extract semantic role labeling (SRL) results.

        Uses the model's SRL capability to identify predicate-argument
        structures.  Returns structured (predicate, role_label, argument)
        triples such as ("修理", "ARG0", "张三") meaning 张三 is the agent
        of the predicate 修理.

        Common role labels from HanLP SRL:
            ARG0  — agent/experiencer
            ARG1  — patient/theme
            ARG2  — recipient/beneficiary
            ARGM-LOC — location modifier
            ARGM-TMP — temporal modifier
            ARGM-MNR — manner modifier
            PRED  — the predicate itself

        Args:
            text: Input text

        Returns:
            List of (predicate, role_label, argument_text) tuples
        """
        if not self._loaded:
            self.load()

        try:
            result = self._mtl(text, tasks=["tok", "srl"])
            tok_key = [k for k in result.keys() if k.startswith("tok")][0]
            srl_key = [k for k in result.keys() if k.startswith("srl")][0]
            words = result[tok_key]
            srl_output = result[srl_key]

            roles: list[tuple[str, str, str]] = []
            for pred_frame in srl_output:
                if not pred_frame:
                    continue
                predicate_text = None
                for item in pred_frame:
                    if not isinstance(item, tuple) or len(item) < 4:
                        continue
                    arg_text, role_label, start, end = item[0], item[1], item[2], item[3]
                    if role_label == "PRED":
                        predicate_text = arg_text
                        continue
                    if predicate_text and role_label != "PRED":
                        roles.append((predicate_text, role_label, arg_text))

            return roles

        except Exception as e:
            logger.error(f"SRL extraction failed: {e}")
            return []

    def extract_semantic_dependencies(self, text: str) -> list[tuple[str, str, str]]:
        """
        Extract semantic dependency parsing (SDP) results.

        SDP provides semantic (not syntactic) relations between tokens.
        Unlike syntactic dependency parsing which returns grammatical
        functions (nsubj, dobj), SDP returns semantic roles (Agent,
        Patient, Content, etc.).

        Common SDP labels: Root, Agent, Patient, Experiencer, Content,
        Poss, Loc, Source, Target, Temp, Manner, etc.

        Args:
            text: Input text

        Returns:
            List of (head_word, semantic_relation, dependent_word) triples
        """
        if not self._loaded:
            self.load()

        try:
            result = self._mtl(text, tasks=["tok", "sdp"])
            tok_key = [k for k in result.keys() if k.startswith("tok")][0]
            sdp_key = [k for k in result.keys() if k.startswith("sdp")][0]
            words = result[tok_key]
            sdp_output = result[sdp_key]

            deps: list[tuple[str, str, str]] = []
            for idx, sem_rels in enumerate(sdp_output):
                if idx >= len(words):
                    break
                dependent = words[idx]
                for head_idx, rel_label in sem_rels:
                    if head_idx == 0:
                        head_word = "ROOT"
                    elif 0 < head_idx <= len(words):
                        head_word = words[head_idx - 1]
                    else:
                        continue
                    deps.append((head_word, rel_label, dependent))

            return deps

        except Exception as e:
            logger.error(f"SDP extraction failed: {e}")
            return []

    def resolve_coreferences(
        self, text: str, context_entities: list[tuple[str, str]]
    ) -> list[tuple[str, str]]:
        """
        Resolve pronouns to entities using constituency parsing + rules.

        Uses the model's CON (constituency tree) output to identify
        clause boundaries and NP structures, then resolves pronouns
        to the closest matching entity in the preceding clause.

        Falls back to simple rule-based matching if CON parsing fails.

        Args:
            text: Input text
            context_entities: Previously identified entities as [(entity, type), ...]

        Returns:
            List of (pronoun, resolved_entity) tuples
        """
        if not self._loaded:
            self.load()

        try:
            result = self._mtl(text, tasks=["tok", "ner", "dep", "con"])
            tok_key = [k for k in result.keys() if k.startswith("tok")][0]
            ner_key = [k for k in result.keys() if k.startswith("ner")][0]
            dep_key = [k for k in result.keys() if k.startswith("dep")][0]
            con_key = [k for k in result.keys() if k.startswith("con")][0]
            words = result[tok_key]
            ner_output = result[ner_key]
            deps = result[dep_key]
            con_tree = result[con_key]

            # Build entity list from NER output
            ner_entities: list[tuple[str, str]] = []
            for item in ner_output:
                if isinstance(item, tuple) and len(item) >= 2:
                    ner_entities.append((item[0], TYPE_MAP.get(item[1], item[1])))

            # Merge with context entities
            all_entities = list(context_entities) + ner_entities

            # --- Strategy 1: Constituency-tree-based resolution ---
            resolutions = self._resolve_from_tree(con_tree, words, all_entities)

            # --- Strategy 2: Fallback rule-based for unresolved pronouns ---
            resolved_pronouns = {p for p, _ in resolutions}
            for word in words:
                if word not in ALL_PRONOUNS or word in resolved_pronouns:
                    continue
                resolved = self._match_pronoun(word, all_entities)
                if resolved:
                    resolutions.append((word, resolved))
                    resolved_pronouns.add(word)

            # --- Strategy 3: Zero pronoun detection ---
            has_nsubj = any(deprel == "nsubj" for _, deprel in deps)
            if not has_nsubj:
                last_person = None
                for entity, etype in reversed(all_entities):
                    if etype == "PERSON":
                        last_person = entity
                        break
                if last_person:
                    resolutions.append(("∅", last_person))

            return resolutions

        except Exception as e:
            logger.error(f"Coreference resolution failed: {e}")
            return []

    def _resolve_from_tree(
        self, tree, words: list[str], entities: list[tuple[str, str]]
    ) -> list[tuple[str, str]]:
        """Resolve pronouns using constituency tree structure.

        Strategy: Extract IP (clause) subtrees, collect entities and
        pronouns per clause, then resolve each pronoun to the nearest
        preceding entity of matching type in the previous clause.
        """
        resolutions: list[tuple[str, str]] = []

        # Extract clauses (IP subtrees) with their leaf tokens
        clauses: list[list[str]] = []
        try:
            self._extract_ip_leaves(tree, clauses)
        except Exception:
            return resolutions

        if not clauses:
            return resolutions

        # Build word → entity type mapping
        entity_types: dict[str, str] = {}
        for ent_text, ent_type in entities:
            entity_types[ent_text] = ent_type

        # Track entities seen so far across clauses
        seen_entities: list[tuple[str, str]] = []

        for clause_words in clauses:
            clause_entity_set: set[str] = set()
            for w in clause_words:
                if w in entity_types:
                    clause_entity_set.add(w)
                    if w not in {e for e, _ in seen_entities}:
                        seen_entities.append((w, entity_types[w]))

            # Resolve pronouns in this clause using previously seen entities
            for w in clause_words:
                if w not in ALL_PRONOUNS:
                    continue
                resolved = self._match_pronoun(w, seen_entities)
                if resolved:
                    resolutions.append((w, resolved))

            # Add clause entities to seen list
            for w in clause_words:
                if w in entity_types and w not in {e for e, _ in seen_entities}:
                    seen_entities.append((w, entity_types[w]))

        return resolutions

    @staticmethod
    def _extract_ip_leaves(tree, result: list[list[str]]) -> None:
        """Recursively extract leaves from IP (clause) subtrees."""
        if not hasattr(tree, '__iter__'):
            return
        label = tree.label() if hasattr(tree, 'label') else ''
        if label == 'IP':
            leaves = []
            for subtree in tree:
                if hasattr(subtree, 'label') and subtree.label() in ('PU', '_', 'PU'):
                    continue
                if hasattr(subtree, 'leaves'):
                    leaves.extend(subtree.leaves())
                elif isinstance(subtree, str):
                    leaves.append(subtree)
            if leaves:
                result.append(leaves)
        else:
            for subtree in tree:
                if hasattr(subtree, '__iter__') and not isinstance(subtree, str):
                    HanLPEngine._extract_ip_leaves(subtree, result)

    def _match_pronoun(
        self, pronoun: str, context_entities: list[tuple[str, str]]
    ) -> Optional[str]:
        candidates = []
        if pronoun in PRONOUN_MALE:
            candidates = [e for e, t in context_entities if t == "PERSON"]
        elif pronoun in PRONOUN_FEMALE:
            candidates = [e for e, t in context_entities if t == "PERSON"]
        elif pronoun in PRONOUN_IT:
            candidates = [
                e for e, t in context_entities if t in ("ORGANIZATION", "PRODUCT", "TECHNOLOGY")
            ]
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

    def _load_domain_dictionary(self) -> None:
        """Load domain dictionary from JSON file and register custom entities.

        Reads configs/domain_dictionary.json, groups terms by type, and
        registers them as custom entities via add_custom_entities().
        """
        import json
        import os

        try:
            if not os.path.exists(self._domain_dictionary_path):
                logger.warning(f"Domain dictionary not found at {self._domain_dictionary_path}, skipping auto-load")
                return

            with open(self._domain_dictionary_path, "r", encoding="utf-8") as f:
                dictionary_data = json.load(f)

            terms = dictionary_data.get("terms", {})
            if not terms:
                logger.warning(f"No terms found in domain dictionary at {self._domain_dictionary_path}")
                return

            # Group terms by type
            terms_by_type: dict[str, list[str]] = {}
            for term_name, term_info in terms.items():
                entity_type = term_info.get("type", "PRODUCT")
                if entity_type not in terms_by_type:
                    terms_by_type[entity_type] = []
                terms_by_type[entity_type].append(term_name)

                # Also add aliases if present
                aliases = term_info.get("aliases", [])
                for alias in aliases:
                    terms_by_type[entity_type].append(alias)

            # Register terms grouped by type
            total_terms = 0
            for entity_type, term_list in terms_by_type.items():
                if term_list:
                    self.add_custom_entities(term_list, entity_type)
                    logger.info(f"Loaded {len(term_list)} {entity_type} terms from domain dictionary")
                    total_terms += len(term_list)

            logger.info(f"Domain dictionary loaded successfully: {total_terms} total terms")

        except Exception as e:
            logger.error(f"Failed to load domain dictionary from {self._domain_dictionary_path}: {e}")

    def reload_domain_dictionary(self) -> int:
        """Reload domain dictionary from file.

        Clears existing custom entities, re-reads the JSON file,
        and re-registers all terms.

        Returns:
            Number of terms loaded
        """
        import json
        import os

        try:
            # Clear existing custom entities
            self._custom_entities.clear()
            # Note: jieba.del_word() would be needed to clear jieba's dict,
            # but jieba doesn't provide a way to clear all custom words.
            # For now, we just clear our internal tracking dict.

            if not os.path.exists(self._domain_dictionary_path):
                logger.warning(f"Domain dictionary not found at {self._domain_dictionary_path}")
                return 0

            with open(self._domain_dictionary_path, "r", encoding="utf-8") as f:
                dictionary_data = json.load(f)

            terms = dictionary_data.get("terms", {})
            if not terms:
                logger.warning(f"No terms found in domain dictionary at {self._domain_dictionary_path}")
                return 0

            # Group terms by type
            terms_by_type: dict[str, list[str]] = {}
            for term_name, term_info in terms.items():
                entity_type = term_info.get("type", "PRODUCT")
                if entity_type not in terms_by_type:
                    terms_by_type[entity_type] = []
                terms_by_type[entity_type].append(term_name)

                # Also add aliases if present
                aliases = term_info.get("aliases", [])
                for alias in aliases:
                    terms_by_type[entity_type].append(alias)

            # Register terms grouped by type
            total_terms = 0
            for entity_type, term_list in terms_by_type.items():
                if term_list:
                    self.add_custom_entities(term_list, entity_type)
                    total_terms += len(term_list)

            logger.info(f"Domain dictionary reloaded successfully: {total_terms} total terms")
            return total_terms

        except Exception as e:
            logger.error(f"Failed to reload domain dictionary from {self._domain_dictionary_path}: {e}")
            return 0

    @staticmethod
    def _parse_srl(srl_output) -> list[tuple[str, str, str]]:
        """Parse raw SRL output into (predicate, role_label, argument) tuples."""
        if not srl_output:
            return []
        roles: list[tuple[str, str, str]] = []
        for pred_frame in srl_output:
            if not pred_frame:
                continue
            predicate_text = None
            for item in pred_frame:
                if not isinstance(item, tuple) or len(item) < 4:
                    continue
                arg_text, role_label = item[0], item[1]
                if role_label == "PRED":
                    predicate_text = arg_text
                    continue
                if predicate_text and role_label != "PRED":
                    roles.append((predicate_text, role_label, arg_text))
        return roles

    @staticmethod
    def _parse_sdp(words: list[str], sdp_output) -> list[tuple[str, str, str]]:
        """Parse raw SDP output into (head_word, semantic_relation, dependent) triples."""
        if not sdp_output or not words:
            return []
        deps: list[tuple[str, str, str]] = []
        for idx, sem_rels in enumerate(sdp_output):
            if idx >= len(words):
                break
            dependent = words[idx]
            for head_idx, rel_label in sem_rels:
                if head_idx == 0:
                    head_word = "ROOT"
                elif 0 < head_idx <= len(words):
                    head_word = words[head_idx - 1]
                else:
                    continue
                deps.append((head_word, rel_label, dependent))
        return deps

    # ------------------------------------------------------------------ #
    #  Parallel batch processing (GPU batch inference)
    # ------------------------------------------------------------------ #

    def _parse_entities(self, ner_output, text: str = "") -> list[tuple[str, str, float]]:
        """Parse raw NER output into structured entity tuples.

        Args:
            ner_output: NER result list (list of tuples from HanLP).
            text: Original text, used for merging custom entities.

        Returns:
            List of (entity_text, unified_type, confidence) tuples.
        """
        if not ner_output:
            return []

        entities: list[tuple[str, str, float]] = []
        for item in ner_output:
            if isinstance(item, tuple) and len(item) >= 2:
                entity_text = item[0]
                raw_type = item[1]
                unified_type = TYPE_MAP.get(raw_type, raw_type)
                confidence = self._compute_confidence(entity_text, unified_type)
                entities.append((entity_text, unified_type, confidence))

        # Merge custom entities
        if text:
            for word, entity_type in self._custom_entities.items():
                if word in text:
                    already_found = any(e == word for e, _, _ in entities)
                    if not already_found:
                        entities.append((word, entity_type, 0.7))

        return entities

    @staticmethod
    def _find_dep_path(
        src: int,
        dst: int,
        parent_map: dict[int, int],
        words: list[str],
        token_entity_map: dict[int, str],
    ) -> list[str]:
        """Find shortest path between two token positions in the dep tree.

        Returns the list of intermediate non-entity words on the path.
        """
        if src == dst:
            return []

        # Build adjacency list (bidirectional)
        children_map: dict[int, list[int]] = {}
        for child, parent in parent_map.items():
            children_map.setdefault(parent, []).append(child)

        # BFS from src to dst
        visited: set[int] = {src}
        queue: list[tuple[int, list[str]]] = [(src, [])]

        while queue:
            cur, path = queue.pop(0)
            if len(path) > 5:  # limit path length
                continue

            # Neighbors: parent + children
            neighbors = []
            if cur in parent_map:
                neighbors.append(parent_map[cur])
            if cur in children_map:
                neighbors.extend(children_map[cur])

            for nb in neighbors:
                if nb in visited:
                    continue
                visited.add(nb)
                nb_word = words[nb]
                nb_entity = token_entity_map.get(nb)
                new_path = path.copy()
                if not nb_entity:
                    new_path.append(nb_word)
                if nb == dst:
                    return new_path
                queue.append((nb, new_path))

        return []  # no path found

    def _infer_entity_relations(
        self,
        words: list[str],
        ner_output: list,
        deps: list,
    ) -> list[tuple[str, str, str, str]]:
        """Infer entity-to-entity relations from dependency paths.

        Strategy: for every pair of entities that share a dependency path
        (grandparent-parent-child or parent-child) through a bridge word,
        emit (entity1, bridge_semantic, entity2, deprel) where the bridge
        is the non-entity word connecting them.

        Additionally, co-occurring entities in the same clause (bounded by
        punctuation) that have no explicit dependency link are connected
        via ``co_occur``.
        """
        ner_entities: dict[str, str] = {}
        for item in ner_output:
            if isinstance(item, tuple) and len(item) >= 2:
                ner_entities[item[0]] = TYPE_MAP.get(item[1], item[1])

        entity_list = list(ner_entities.keys())

        # Build token → entity mapping (including multi-token entities)
        token_entity_map: dict[int, str] = {}
        for i, w in enumerate(words):
            best_ent = None
            best_len = 0
            for ent in entity_list:
                # Exact match
                if w == ent:
                    best_ent = ent
                    best_len = len(ent)
                    break
                # Token is part of entity or entity contains token
                if w in ent or ent in w:
                    if len(ent) > best_len:
                        best_ent = ent
                        best_len = len(ent)
            if best_ent:
                token_entity_map[i] = best_ent

        # Build parent map: child_idx → parent_idx
        parent_map: dict[int, int] = {}
        for idx, (head_idx, _deprel) in enumerate(deps):
            if head_idx > 0:
                parent_map[idx] = head_idx - 1

        def _entity_at(idx: int) -> str | None:
            return token_entity_map.get(idx)

        relations: list[tuple[str, str, str, str]] = []
        seen: set[tuple[str, str, str]] = set()

        def _add(s: str, p: str, o: str, dep: str) -> None:
            key = (s, p, o)
            if key not in seen and s != o:
                seen.add(key)
                relations.append((s, p, o, dep))

        # --- Strategy 1: Direct dependency links between entities ---
        for idx, (head_idx, deprel) in enumerate(deps):
            if head_idx <= 0:
                continue
            head_pos = head_idx - 1
            child_entity = _entity_at(idx)
            head_entity = _entity_at(head_pos)
            if child_entity and head_entity and child_entity != head_entity:
                semantic_rel = DEPREL_MAP.get(deprel, "related_to")
                if deprel == "nsubj":
                    _add(child_entity, semantic_rel, head_entity, deprel)
                elif deprel == "dobj":
                    _add(head_entity, semantic_rel, child_entity, deprel)
                else:
                    _add(head_entity, semantic_rel, child_entity, deprel)

        # --- Strategy 2: Shortest-path between entity pairs via dep tree ---
        # For each pair of entity tokens, find the shortest path in the
        # dependency tree and use the intermediate words as relation label.
        entity_positions: dict[str, list[int]] = {}
        for idx, ent in token_entity_map.items():
            entity_positions.setdefault(ent, []).append(idx)

        entity_names = list(entity_positions.keys())
        for i, ent_a in enumerate(entity_names):
            for ent_b in entity_names[i + 1:]:
                # Find shortest path between any token of ent_a and any token of ent_b
                best_path: list[str] = []
                for pos_a in entity_positions[ent_a]:
                    for pos_b in entity_positions[ent_b]:
                        path = self._find_dep_path(pos_a, pos_b, parent_map, words, token_entity_map)
                        if path and (not best_path or len(path) < len(best_path)):
                            best_path = path
                if best_path:
                    # The path words (excluding endpoints which are entities) form the label
                    bridge_label = "_".join(best_path) if best_path else "related_to"
                    _add(ent_a, bridge_label, ent_b, "dep_path")
                    _add(ent_b, bridge_label, ent_a, "dep_path")

        # --- Strategy 3: Co-occurrence within same clause ---
        # Split into clauses by punctuation, then connect entities
        clause_boundaries = set()
        for i, w in enumerate(words):
            if w in ("，", "。", "、", "；", "，", "：", "！", "？", ",", ".", ";"):
                clause_boundaries.add(i)

        clause_entities: list[list[str]] = []
        current_clause: list[str] = []
        for i, w in enumerate(words):
            ent = _entity_at(i)
            if ent and ent not in current_clause:
                current_clause.append(ent)
            if i in clause_boundaries or i == len(words) - 1:
                if current_clause:
                    clause_entities.append(current_clause)
                current_clause = []

        for ents in clause_entities:
            for i in range(len(ents)):
                for j in range(i + 1, len(ents)):
                    _add(ents[i], "co_occur", ents[j], "co_occur")
                    _add(ents[j], "co_occur", ents[i], "co_occur")

        return relations

    def _parse_relations_from_results(
        self, words, ner_output, deps
    ) -> list[tuple[str, str, str, str]]:
        """Parse dependency + NER results into relation tuples.

        Returns both:
        - Word-level dependency relations (for PG Facts) where at least
          one endpoint is an entity (resolved via pronoun matching).
        - Entity-to-entity inferred relations (for Neo4j).

        All relations are returned in a flat list; downstream consumers
        can filter by their needs.
        """
        ner_entities: dict[str, str] = {}
        entity_list: list[str] = []
        for item in ner_output:
            if isinstance(item, tuple) and len(item) >= 2:
                ent_text = item[0]
                ner_entities[ent_text] = TYPE_MAP.get(item[1], item[1])
                entity_list.append(ent_text)

        entity_set = set(entity_list)

        def _resolve(word: str) -> str:
            """Resolve a token to the best matching NER entity."""
            if word in ner_entities:
                return word
            for ent in entity_list:
                if word in ent:
                    return ent
            if word in ALL_PRONOUNS:
                resolved = self._match_pronoun(
                    word,
                    [(e, t) for e, t in ner_entities.items()],
                )
                if resolved:
                    return resolved
            return word

        # --- Word-level dependency relations (original logic) ---
        word_relations: list[tuple[str, str, str, str]] = []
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
                word_relations.append((subject, semantic_rel, obj, deprel))
            elif deprel == "dobj":
                subject = _resolve(head)
                obj = _resolve(dependent)
                word_relations.append((subject, semantic_rel, obj, deprel))
            else:
                head_resolved = _resolve(head)
                dep_resolved = _resolve(dependent)
                word_relations.append((head_resolved, semantic_rel, dep_resolved, deprel))

        # --- Entity-level inferred relations ---
        entity_relations = self._infer_entity_relations(words, ner_output, deps)

        # Merge: entity relations first (higher quality), then word relations
        seen: set[tuple[str, str, str]] = set()
        merged: list[tuple[str, str, str, str]] = []
        for r in entity_relations + word_relations:
            key = (r[0], r[1], r[2])
            if key not in seen:
                seen.add(key)
                merged.append(r)

        return merged

    def _extract_single(self, text: str, extract_relations: bool) -> dict:
        """Extract NLP features from a single text.

        Returns a unified result dict with all NLP annotations.
        """
        entities = self.extract_entities(text)
        relations = self.extract_relations(text) if extract_relations else []
        keywords = self.extract_keywords(text)
        semantic_roles = self.extract_semantic_roles(text)
        semantic_deps = self.extract_semantic_dependencies(text) if extract_relations else []
        return {
            "entities": entities,
            "relations": relations,
            "keywords": keywords,
            "semantic_roles": semantic_roles,
            "semantic_deps": semantic_deps,
        }

    def _serial_extract(self, texts: list[str], extract_relations: bool) -> list[dict]:
        """Serial fallback: process texts one-by-one with per-item isolation."""
        results: list[dict] = []
        for text in texts:
            try:
                results.append(self._extract_single(text, extract_relations))
            except Exception:
                results.append({})
        return results

    def batch_extract_parallel(
        self, texts: list[str], extract_relations: bool = True
    ) -> list[dict]:
        """
        Batch extract NLP features using HanLP native List[str] batch API.

        Sends all texts to ``_mtl`` in a **single call** for GPU batch
        inference, then parses each Document independently.

        Args:
            texts: List of input texts.
            extract_relations: Whether to extract dependency-based relations.

        Returns:
            List of dicts, each with ``entities``, ``relations``,
            ``keywords``, ``semantic_roles``, ``semantic_deps``.
        """
        if not texts:
            return []

        if len(texts) == 1:
            return [self._extract_single(texts[0], extract_relations)]

        tasks = ["tok", "pos", "ner", "srl", "dep", "sdp"] if extract_relations else ["tok", "pos", "ner", "srl"]

        try:
            doc = self._mtl(texts, tasks=tasks)

            # Dynamic key lookup (key names vary by model variant)
            ner_key = [k for k in doc.keys() if k.startswith("ner")][0]
            ner_results = doc[ner_key]

            tok_key = [k for k in doc.keys() if k.startswith("tok")][0]
            pos_key = [k for k in doc.keys() if k.startswith("pos")][0]
            srl_key = [k for k in doc.keys() if k.startswith("srl")][0]
            tok_results = doc[tok_key]
            pos_results = doc[pos_key]
            srl_results = doc[srl_key]

            dep_results = sdp_results = None
            if extract_relations:
                dep_key = [k for k in doc.keys() if k.startswith("dep")][0]
                sdp_key = [k for k in doc.keys() if k.startswith("sdp")][0]
                dep_results = doc[dep_key]
                sdp_results = doc[sdp_key]

            results: list[dict] = []
            for i, text in enumerate(texts):
                try:
                    entities = self._parse_entities(ner_results[i], text)

                    relations = []
                    if extract_relations and tok_results and dep_results:
                        relations = self._parse_relations_from_results(
                            tok_results[i], ner_results[i], dep_results[i]
                        )

                    # Parse SRL semantic roles
                    semantic_roles = self._parse_srl(srl_results[i] if i < len(srl_results) else [])

                    # Parse SDP semantic dependencies
                    semantic_deps = []
                    if extract_relations and sdp_results and i < len(sdp_results):
                        semantic_deps = self._parse_sdp(tok_results[i], sdp_results[i])

                    keywords = self.extract_keywords(text)

                    results.append(
                        {
                            "entities": entities,
                            "relations": relations,
                            "keywords": keywords,
                            "semantic_roles": semantic_roles,
                            "semantic_deps": semantic_deps,
                        }
                    )
                except Exception as e:
                    logger.error(f"Batch item {i} failed: {e}")
                    results.append({"entities": [], "relations": [], "keywords": [], "semantic_roles": [], "semantic_deps": []})

            return results

        except Exception as e:
            logger.error(f"Batch processing failed, falling back to serial: {e}")
            return self._serial_extract(texts, extract_relations)



    def extract_keywords(self, text: str, top_k: int = 10) -> list[tuple[str, float]]:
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


def get_hanlp_engine(
    model: str = "electra-small-mtl",
    nlp_config: Optional["NLPConfig"] = None,
) -> HanLPEngine:
    global _engine

    if _engine is None:
        _engine = HanLPEngine(model)
        _engine.load(nlp_config=nlp_config)

    return _engine
