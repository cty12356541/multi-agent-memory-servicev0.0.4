"""
Semantic Chunker - Intelligent text segmentation based on HanLP.

Priorities:
1. Paragraph boundary (\n\n)
2. Sentence boundary (。！？)
3. Sub-sentence boundary (，；)
4. Forced截断 (only when necessary)

This module does NOT call any LLM APIs - completely LLM-free.
"""

import logging
import re
from typing import Optional

logger = logging.getLogger(__name__)


# Boundary scoring for priority
BOUNDARY_SCORES = {
    "paragraph": 100,  # \n\n
    "sentence": 90,     # 。！？.!?
    "subsentence": 60,   # ，；,;
}


class SemanticChunker:
    """
    Semantic text chunker with multi-level boundary detection.
    """
    
    def __init__(
        self,
        chunk_size: int = 500,
        chunk_overlap: int = 50,
        min_chunk_size: int = 100,
        max_chunk_size: int = 1000,
    ):
        """
        Initialize chunker.
        
        Args:
            chunk_size: Target chunk size (default: 500 chars)
            chunk_overlap: Overlap between chunks (default: 50 chars)
            min_chunk_size: Minimum chunk size
            max_chunk_size: Maximum chunk size
        """
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.min_chunk_size = min_chunk_size
        self.max_chunk_size = max_chunk_size
        
        # Boundary regex patterns
        self._paragraph_pattern = re.compile(r"\n\s*\n")
        self._sentence_pattern = re.compile(r"[。！？\.!?]+")
        self._subsentence_pattern = re.compile(r"[，；,;]+")
    
    def chunk(self, text: str) -> list[dict]:
        """
        Split text into semantic chunks.
        
        Args:
            text: Input text
            
        Returns:
            List of chunk dicts:
            [
                {
                    "text": "chunk text",
                    "start": 0,
                    "end": 500,
                    "score": 90  # boundary priority
                },
                ...
            ]
        """
        if not text or len(text) < self.min_chunk_size:
            return [{"text": text, "start": 0, "end": len(text), "score": 0}]
        
        # Find all potential boundaries with scores
        boundaries = self._find_boundaries(text)
        
        # If text is small enough, return as single chunk
        if len(text) <= self.chunk_size:
            return [{"text": text, "start": 0, "end": len(text), "score": 0}]
        
        # Split into chunks using boundaries
        chunks = self._split_chunks(text, boundaries)
        
        return chunks
    
    def _find_boundaries(self, text: str) -> list[tuple[int, int, str]]:
        """
        Find all semantic boundaries with scores.
        
        Returns:
            List of (position, score, type) tuples sorted by position
        """
        boundaries = []
        
        # Paragraph boundaries (\n\n)
        for match in self._paragraph_pattern.finditer(text):
            boundaries.append((match.end(), BOUNDARY_SCORES["paragraph"], "paragraph"))
        
        # Sentence boundaries
        for match in self._sentence_pattern.finditer(text):
            boundaries.append((match.end(), BOUNDARY_SCORES["sentence"], "sentence"))
        
        # Sub-sentence boundaries
        for match in self._subsentence_pattern.finditer(text):
            boundaries.append((match.end(), BOUNDARY_SCORES["subsentence"], "subsentence"))
        
        # Sort by position
        boundaries.sort(key=lambda x: x[0])
        
        return boundaries
    
    def _split_chunks(
        self, 
        text: str, 
        boundaries: list[tuple[int, int, str]]
    ) -> list[dict]:
        """
        Split text into chunks using boundaries.
        """
        chunks = []
        start = 0
        text_len = len(text)
        
        while start < text_len:
            # Find the best cut point within chunk_size
            target_end = min(start + self.chunk_size, text_len)
            
            # Look for boundaries within range
            cut_point = target_end
            best_score = 0
            
            for pos, score, btype in boundaries:
                if start < pos <= target_end:
                    # Prefer higher score boundaries
                    if score > best_score:
                        cut_point = pos
                        best_score = score
                elif pos > target_end:
                    break
            
            # Ensure minimum chunk size
            if cut_point - start < self.min_chunk_size:
                # Force split at chunk_size
                cut_point = min(start + self.chunk_size, text_len)
                best_score = 0
            
            chunk_text = text[start:cut_point]
            chunks.append({
                "text": chunk_text,
                "start": start,
                "end": cut_point,
                "score": best_score,
            })
            
            # Move to next chunk with overlap
            start = cut_point - self.chunk_overlap
            if start < 0:
                start = cut_point
        
        # Merge tiny chunks
        chunks = self._merge_small_chunks(chunks)
        
        return chunks
    
    def _merge_small_chunks(self, chunks: list[dict]) -> list[dict]:
        """
        Merge tiny chunks with neighbors.
        """
        if not chunks:
            return chunks
        
        merged = []
        current = chunks[0]
        
        for chunk in chunks[1:]:
            current_len = len(current["text"])
            chunk_len = len(chunk["text"])
            
            # Merge if either chunk is too small
            if current_len < self.min_chunk_size or chunk_len < self.min_chunk_size:
                current = {
                    "text": current["text"] + " " + chunk["text"],
                    "start": current["start"],
                    "end": chunk["end"],
                    "score": max(current["score"], chunk["score"]),
                }
            else:
                merged.append(current)
                current = chunk
        
        merged.append(current)
        return merged
    
    def chunk_to_texts(self, text: str) -> list[str]:
        """
        Convenience method returning just text chunks.
        
        Args:
            text: Input text
            
        Returns:
            List of text chunks
        """
        return [c["text"] for c in self.chunk(text)]