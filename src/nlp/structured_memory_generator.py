"""
Structured Memory Generator - Complete text to MemCube pipeline.

Integrates:
- HanLP NLP engine
- Semantic chunker
- MemCube model

This module does NOT call any LLM APIs - completely LLM-free.
"""

import logging
from typing import Optional

from .hanlp_engine import get_hanlp_engine, HanLPEngine
from .semantic_chunker import SemanticChunker
from .memcube import MemCubeSchema, MemCubeType, create_memcube

logger = logging.getLogger(__name__)


class StructuredMemoryGenerator:
    """
    Generates structured MemCube from raw text.
    
    Pipeline:
    1. Clean text (optional)
    2. Semantic chunking
    3. For each chunk:
       a. Entity extraction (NER)
       b. Relation extraction
       c. Keyword extraction
       d. Time identification
    4. Create MemCube with all annotations
    """
    
    def __init__(
        self,
        chunk_size: int = 500,
        chunk_overlap: int = 50,
        hanlp_model: str = "bi-lstm-crf",
    ):
        """
        Initialize generator.
        
        Args:
            chunk_size: Chunk size for semantic chunker
            chunk_overlap: Chunk overlap
            hanlp_model: HanLP model to use
        """
        self.hanlp = get_hanlp_engine(hanlp_model)
        self.chunker = SemanticChunker(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
    
    def generate(
        self,
        text: str,
        mem_type: str = "knowledge",
        extract_relations: bool = True,
    ) -> list[MemCubeSchema]:
        """
        Generate MemCube list from text.
        
        Args:
            text: Input text
            mem_type: Memory type (knowledge, event, preference, parameter)
            extract_relations: Whether to extract relations
            
        Returns:
            List of MemCube (one per chunk)
        """
        if not text:
            return []
        
        # Step 1: Semantic chunking
        chunks = self.chunker.chunk(text)
        
        # Step 2: Process each chunk
        memcubes = []
        for chunk in chunks:
            chunk_text = chunk["text"]
            
            # Extract NLP features
            entities = self.hanlp.extract_entities(chunk_text)
            relations = self.hanlp.extract_relations(chunk_text) if extract_relations else []
            keywords = self.hanlp.extract_keywords(chunk_text)
            
            # Extract temporal info
            temporal = self._extract_temporal(chunk_text)
            
            # Create MemCube
            memcube = create_memcube(
                text=chunk_text,
                mem_type=mem_type,
                entities=entities,
                relations=relations,
                keywords=[k for k, _ in keywords],
                temporal=temporal,
            )
            
            memcubes.append(memcube)
        
        logger.info(f"Generated {len(memcubes)} MemCubes from {len(text)} chars")
        return memcubes
    
    def generate_single(
        self,
        text: str,
        mem_type: str = "knowledge",
    ) -> Optional[MemCubeSchema]:
        """
        Generate single MemCube (no chunking).
        
        Use when text is already a single logical unit.
        """
        if not text:
            return None
        
        # Extract NLP features
        entities = self.hanlp.extract_entities(text)
        relations = self.hanlp.extract_relations(text)
        keywords = self.hanlp.extract_keywords(text)
        temporal = self._extract_temporal(text)
        
        return create_memcube(
            text=text,
            mem_type=mem_type,
            entities=entities,
            relations=relations,
            keywords=[k for k, _ in keywords],
            temporal=temporal,
        )
    
    def _extract_temporal(self, text: str) -> Optional[str]:
        """
        Extract temporal information from text.
        
        Returns:
            Temporal string like "2023-Q4", "2023-05-15", "上周", etc.
        """
        import re
        
        # Common patterns
        patterns = [
            r"(\d{4})[年/-](\d{1,2})[月/-]?(\d{1,2})?",  # 2023-05-15
            r"(\d{4})[年/-]Q([1-4])",  # 2023-Q4
            r"(\d{4})年",  # 2023年
            r"(上|这|下)(周|月|年)",  # 上周/这月/下年
            r"(昨天|今天|明天|前天|后天)",
            r"(\d{1,2})[时分]钟",  # 3点钟
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                return match.group(0)
        
        return None