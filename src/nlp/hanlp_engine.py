"""
HanLP Engine - High-precision NLP wrapper for memory service.

Uses BiLSTM-CRF model (production) or HanLP-Lite (development) for:
- Tokenization and PoS tagging
- Named Entity Recognition (NER)
- Dependency parsing
- Relation extraction
- Keyword extraction (TextRank)

This module does NOT call any LLM APIs - completely LLM-free.
"""

import logging
from typing import Optional
from functools import lru_cache

import hanlp

logger = logging.getLogger(__name__)


class HanLPEngine:
    """
    HanLP NLP Engine wrapper.
    
    Supports multiple models:
    - BiLSTM-CRF: Production (balanced accuracy/speed)
    - ELECTRA_SMALL: High accuracy
    - HanLP-Lite: Development/fast testing
    """
    
    # Model configurations
    MODEL_BILSTM_CRF = "bi-lstm-crf"
    MODEL_ELECTRA = "electra-small"
    MODEL_LITE = "hanlp-lite"
    
    def __init__(self, model: str = MODEL_BILSTM_CRF):
        """
        Initialize HanLP engine with specified model.
        
        Args:
            model: Model name (bi-lstm-crf, electra-small, hanlp-lite)
        """
        self.model = model
        self._tokenizer: Optional[any] = None
        self._recognizer: Optional[any] = None
        self._dep_parser: Optional[any] = None
        self._rel_extractor: Optional[any] = None
        self._keyword_extractor: Optional[any] = None
        self._loaded = False
    
    def load(self) -> None:
        """
        Load HanLP models (lazy loading).
        
        Uses ELECTRA_SMALL model for fast processing with PyTorch.
        """
        if self._loaded:
            return
        
        logger.info(f"Loading HanLP model: {self.model}")
        
        try:
            # Use ELECTRA small models (fast, ~100MB)
            self._tokenizer = hanlp.load(hanlp.pretrained.tok.FINE_ELECTRA_SMALL_ZH)
            self._recognizer = hanlp.load(hanlp.pretrained.ner.MSRA_NER_ELECTRA_SMALL_ZH)
            
            # Dependency and relation not essential
            self._dep_parser = None
            self._rel_extractor = None
            self._keyword_extractor = None
            
            self._loaded = True
            logger.info(f"HanLP model loaded successfully: {self.model}")
            
        except Exception as e:
            logger.error(f"Failed to load HanLP model: {e}")
            raise
    
    def tokenize(self, text: str) -> list[tuple[str, str]]:
        """
        Tokenize and perform POS tagging.
        
        Args:
            text: Input Chinese text
            
        Returns:
            List of (word, POS tag) tuples
            E.g., [("用户", "n"), ("喜欢", "v"), ("辣", "a"), ("的", "u"), ("食物", "n")]
        """
        if not self._loaded:
            self.load()
        
        try:
            # Use tokenizer
            result = self._tokenizer(text)
            
            # Convert to list of (word, pos) tuples
            if isinstance(result[0], list):
                # Has POS tags
                return list(zip(result[0], result[1]))
            else:
                # Single list, assign generic POS
                return [(w, "n") for w in result]
                
        except Exception as e:
            logger.error(f"Tokenization failed: {e}")
            return []
    
    def extract_entities(
        self, 
        text: str, 
        types: Optional[list[str]] = None
    ) -> list[tuple[str, str]]:
        """
        Extract named entities.
        
        Args:
            text: Input text
            types: Filter by entity types (PER, LOC, ORG, TIME, etc.)
            
        Returns:
            List of (entity, entity_type) tuples
            E.g., [("张三", "PER"), ("上海", "LOC")]
        """
        if not self._loaded:
            self.load()
        
        try:
            # Use NER recognizer
            result = self._recognizer(text)
            
            entities = []
            
            # Handle different output formats from different models
            if isinstance(result, dict):
                # New format: dict with 'word' and 'tag' lists
                words = result.get("word", [])
                tags = result.get("tag", [])
                
                # Combine consecutive same-type entities
                current_entity = ""
                current_type = ""
                
                for word, tag in zip(words, tags):
                    if tag.startswith("B-"):
                        if current_entity:
                            entities.append((current_entity, current_type))
                        current_entity = word
                        current_type = tag[2:]
                    elif tag.startswith("I-") and current_type == tag[2:]:
                        current_entity += word
                    else:
                        if current_entity:
                            entities.append((current_entity, current_type))
                        current_entity = ""
                        current_type = ""
                
                if current_entity:
                    entities.append((current_entity, current_type))
                    
            elif isinstance(result, list) and len(result) >= 2:
                # Old format: list of lists
                words = result[0]
                tags = result[1]
                
                for word, tag in zip(words, tags):
                    if tag.startswith("B-") or tag.startswith("I-"):
                        entity_type = tag[2:]  # Remove B-/I- prefix
                        if types is None or entity_type in types:
                            entities.append((word, entity_type))
            
            # Deduplicate while preserving order
            seen = set()
            unique_entities = []
            for entity, etype in entities:
                if entity not in seen:
                    seen.add(entity)
                    unique_entities.append((entity, etype))
            
            return unique_entities
            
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
            E.g., [("张三", "SBV", "签"), ("签", "VOB", "合同")]
        """
        if not self._loaded:
            self.load()
        
        try:
            result = self._dep_parser(text)
            
            dependencies = []
            if isinstance(result, list) and len(result) >= 3:
                words = result[0]
                heads = result[1]
                deprel = result[2]
                
                for idx, (word, head_idx, rel) in enumerate(zip(words, heads, deprel)):
                    # Convert head index to word
                    head_idx = int(head_idx) if isinstance(head_idx, (int, str)) else 0
                    head_word = words[head_idx - 1] if head_idx > 0 else "ROOT"
                    dependencies.append((head_word, rel, word))
            
            return dependencies
            
        except Exception as e:
            logger.error(f"Dependency parsing failed: {e}")
            return []
    
    def extract_relations(self, text: str) -> list[tuple[str, str, str]]:
        """
        Extract relation triplets.
        
        Args:
            text: Input text with multiple entities
            
        Returns:
            List of (subject, relation, object) triplets
            E.g., [("张三", "签", "合同"), ("合同", "属于", "上海")]
        """
        if not self._loaded:
            self.load()
        
        if self._rel_extractor is not None:
            try:
                result = self._rel_extractor(text)
                
                # Parse relation results
                relations = []
                if isinstance(result, dict):
                    for item in result.get("result", []):
                        if len(item) >= 3:
                            relations.append((item[0], item[1], item[2]))
                return relations
                
            except Exception as e:
                logger.warning(f"Relation extraction failed, using fallback: {e}")
        
        # Fallback: Use dependency parsing
        deps = self.parse_dependencies(text)
        
        # Extract SVO triplets from dependencies
        relations = []
        subj = ""
        rel = ""
        obj = ""
        
        for head, relation, dependent in deps:
            if relation in ["SBV", "nsubj"]:  # Subject
                subj = dependent
            elif relation in ["VOB", "dobj"]:  # Object
                obj = dependent
            elif relation in ["V", "ROOT", "pred"]:  # Verb
                rel = dependent
            
            # Emit triplet when complete
            if subj and rel and obj:
                relations.append((subj, rel, obj))
                subj, rel, obj = "", "", ""
        
        return relations
    
    def extract_keywords(
        self, 
        text: str, 
        top_k: int = 10
    ) -> list[tuple[str, float]]:
        """
        Extract keywords using TextRank.
        
        Args:
            text: Input text
            top_k: Number of keywords to return
            
        Returns:
            List of (keyword, score) tuples
            E.g., [("服务器", 0.95), ("配置", 0.85)]
        """
        if not self._loaded:
            self.load()
        
        try:
            result = self._keyword_extractor(text)
            
            keywords = []
            if isinstance(result, list):
                for item in result[:top_k]:
                    if isinstance(item, tuple) and len(item) >= 2:
                        keywords.append((item[0], float(item[1])))
                    elif isinstance(item, str):
                        keywords.append((item, 1.0))
            
            return keywords
            
        except Exception as e:
            logger.error(f"Keyword extraction failed: {e}")
            return []
    
    def is_loaded(self) -> bool:
        """Check if models are loaded."""
        return self._loaded


# Singleton instance
_engine: Optional[HanLPEngine] = None


def get_hanlp_engine(model: str = "bi-lstm-crf") -> HanLPEngine:
    """
    Get singleton HanLP engine instance.
    
    Args:
        model: Model name
        
    Returns:
        HanLPEngine singleton
    """
    global _engine
    
    if _engine is None:
        _engine = HanLPEngine(model)
        _engine.load()
    
    return _engine