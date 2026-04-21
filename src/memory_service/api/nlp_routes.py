"""
NLP Routes - NLP Processing API endpoints.

Exposes:
- POST /api/v1/nlp/process - Text structured processing
- POST /api/v1/nlp/query - Query processing (rewrite + expand)
- POST /api/v1/nlp/chunk - Semantic chunking
- POST /api/v1/nlp/filter - Multi-dimensional filtering
- POST /api/v1/nlp/stream - Streaming NLP processing
"""

from __future__ import annotations

import logging
from typing import Optional, Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from memory_service.api.dependencies import get_current_principal
from memory_service.core.permissions import AuthPrincipal


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1")


class NLPProcessRequest(BaseModel):
    text: str = Field(..., description="原始文本")
    mem_type: str = Field(default="knowledge", description="Memory type: parameter|event|preference|knowledge")
    extract_relations: bool = Field(default=True, description="是否提取关系")


class NLPProcessResponse(BaseModel):
    success: bool = Field(default=True, description="是否成功")
    memcubes: List[Dict[str, Any]] = Field(default_factory=list, description="生成的 MemCube 列表")
    chunk_count: int = Field(default=0, description="分块数量")
    total_entities: int = Field(default=0, description="实体总数")
    total_keywords: int = Field(default=0, description="关键词总数")


class NLPQueryRequest(BaseModel):
    query: str = Field(..., description="用户查询字符串")


class NLPQueryResponse(BaseModel):
    success: bool = Field(default=True, description="是否成功")
    original: str = Field(..., description="原始查询")
    entities: List[str] = Field(default_factory=list, description="核心实体列表")
    actions: List[str] = Field(default_factory=list, description="动作列表")
    time_range: Optional[Dict[str, Any]] = Field(default=None, description="时间范围")
    rewritten: str = Field(..., description="扩展后的查询")
    filters: Dict[str, Any] = Field(default_factory=dict, description="多维过滤器")


class NLPChunkRequest(BaseModel):
    text: str = Field(..., description="待分块文本")
    chunk_size: int = Field(default=500, description="目标块大小")
    chunk_overlap: int = Field(default=50, description="块重叠大小")
    min_chunk_size: int = Field(default=100, description="最小块大小")
    max_chunk_size: int = Field(default=1000, description="最大块大小")


class NLPChunkResponse(BaseModel):
    success: bool = Field(default=True, description="是否成功")
    chunks: List[Dict[str, Any]] = Field(default_factory=list, description="语义块列表")
    total_chunks: int = Field(default=0, description="总块数")


class NLPFilterRequest(BaseModel):
    entities: Optional[List[str]] = Field(default=None, description="实体列表")
    time_range: Optional[Dict[str, Any]] = Field(default=None, description="时间范围")
    keywords: Optional[List[str]] = Field(default=None, description="关键词列表")
    relation_types: Optional[List[str]] = Field(default=None, description="关系类型列表")


class NLPFilterResponse(BaseModel):
    success: bool = Field(default=True, description="是否成功")
    filters: Dict[str, Any] = Field(default_factory=dict, description="构建的过滤器")


class NLPStreamEvent(BaseModel):
    event: str = Field(..., description="事件类型: phase|entity|keyword|relation|result|error|ping")
    name: Optional[str] = Field(default=None, description="阶段名称")
    data: Optional[Dict[str, Any]] = Field(default=None, description="事件数据")
    text: Optional[str] = Field(default=None, description="文本内容")
    detail: Optional[str] = Field(default=None, description="错误详情")


@router.post("/nlp/process", response_model=NLPProcessResponse)
async def nlp_process(
    request: NLPProcessRequest,
    principal: Optional[AuthPrincipal] = Depends(get_current_principal),
) -> NLPProcessResponse:
    """
    Process raw text into structured MemCube.

    Pipeline:
    1. Semantic chunking
    2. Entity extraction (NER)
    3. Relation extraction
    4. Keyword extraction
    5. Temporal identification
    6. Create MemCube with all annotations
    """
    try:
        try:
            from memory_service.nlp.structured_memory_generator import StructuredMemoryGenerator
        except ImportError:
            from nlp.structured_memory_generator import StructuredMemoryGenerator

        generator = StructuredMemoryGenerator()

        memcubes = generator.generate(
            text=request.text,
            mem_type=request.mem_type,
            extract_relations=request.extract_relations,
        )

        total_entities = 0
        total_keywords = 0
        memcube_dicts = []

        for mc in memcubes:
            mc_dict = mc.to_dict()
            memcube_dicts.append(mc_dict)
            total_entities += len(mc_dict.get("content", {}).get("entities", []))
            total_keywords += len(mc_dict.get("content", {}).get("keywords", []))

        return NLPProcessResponse(
            memcubes=memcube_dicts,
            chunk_count=len(memcubes),
            total_entities=total_entities,
            total_keywords=total_keywords,
        )

    except Exception as e:
        logger.error(f"NLP process error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/nlp/query", response_model=NLPQueryResponse)
async def nlp_query(
    request: NLPQueryRequest,
    principal: Optional[AuthPrincipal] = Depends(get_current_principal),
) -> NLPQueryResponse:
    """
    Process user query.

    Pipeline:
    1. Core entity extraction
    2. Action extraction
    3. Time range identification
    4. Query expansion (rule-based)
    5. Build multi-dimensional filters
    """
    try:
        try:
            from memory_service.nlp.query_processor import QueryProcessor
        except ImportError:
            from nlp.query_processor import QueryProcessor

        processor = QueryProcessor()
        result = processor.process(request.query)

        return NLPQueryResponse(
            original=result.get("original", request.query),
            entities=result.get("entities", []),
            actions=result.get("actions", []),
            time_range=result.get("time_range"),
            rewritten=result.get("rewritten", request.query),
            filters=result.get("filters", {}),
        )

    except Exception as e:
        logger.error(f"NLP query error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/nlp/chunk", response_model=NLPChunkResponse)
async def nlp_chunk(
    request: NLPChunkRequest,
    principal: Optional[AuthPrincipal] = Depends(get_current_principal),
) -> NLPChunkResponse:
    """
    Semantic text chunking.

    Uses multi-level boundary detection:
    1. Paragraph boundary (\\n\\n)
    2. Sentence boundary (。！？)
    3. Sub-sentence boundary (，；)
    4. Forced split (only when necessary)
    """
    try:
        try:
            from memory_service.nlp.semantic_chunker import SemanticChunker
        except ImportError:
            from nlp.semantic_chunker import SemanticChunker

        chunker = SemanticChunker(
            chunk_size=request.chunk_size,
            chunk_overlap=request.chunk_overlap,
            min_chunk_size=request.min_chunk_size,
            max_chunk_size=request.max_chunk_size,
        )

        chunks = chunker.chunk(request.text)

        return NLPChunkResponse(
            chunks=chunks,
            total_chunks=len(chunks),
        )

    except Exception as e:
        logger.error(f"NLP chunk error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/nlp/filter", response_model=NLPFilterResponse)
async def nlp_filter(
    request: NLPFilterRequest,
    principal: Optional[AuthPrincipal] = Depends(get_current_principal),
) -> NLPFilterResponse:
    """
    Build multi-dimensional filters.

    Supports:
    - Entity filtering (exact match)
    - Time range filtering
    - Keyword filtering
    - Relation type filtering
    """
    try:
        try:
            from memory_service.nlp.multi_filter import create_filter
        except ImportError:
            from nlp.multi_filter import create_filter

        filters = create_filter(
            entities=request.entities,
            time_range=request.time_range,
            keywords=request.keywords,
        )

        return NLPFilterResponse(filters=filters)

    except Exception as e:
        logger.error(f"NLP filter error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/nlp/stream")
async def nlp_stream(
    request: NLPProcessRequest,
    principal: Optional[AuthPrincipal] = Depends(get_current_principal),
) -> StreamingResponse:
    """
    Streaming NLP processing with SSE.

    Events:
    - phase: Processing phase changes
    - entity: Entity extracted
    - keyword: Keyword extracted
    - relation: Relation extracted
    - result: Final result
    - error: Error occurred
    - ping: Keepalive
    """
    async def generate():
        import asyncio
        import json

        try:
            try:
                from memory_service.nlp.structured_memory_generator import StructuredMemoryGenerator
            except ImportError:
                from nlp.structured_memory_generator import StructuredMemoryGenerator
            try:
                from memory_service.nlp.semantic_chunker import SemanticChunker
            except ImportError:
                from nlp.semantic_chunker import SemanticChunker
            try:
                from memory_service.nlp.hanlp_engine import get_hanlp_engine
            except ImportError:
                from nlp.hanlp_engine import get_hanlp_engine

            generator = StructuredMemoryGenerator()
            chunker = SemanticChunker()
            hanlp = get_hanlp_engine()

            text = request.text

            yield f"data: {json.dumps({'event': 'phase', 'name': 'chunking', 'data': {}})}\n\n"
            await asyncio.sleep(0.01)

            chunks = chunker.chunk(text)

            yield f"data: {json.dumps({'event': 'phase', 'name': 'processing', 'data': {'chunk_count': len(chunks)}})}\n\n"

            all_memcubes = []
            total_entities = 0
            total_keywords = 0

            for idx, chunk in enumerate(chunks):
                chunk_text = chunk["text"]

                yield f"data: {json.dumps({'event': 'phase', 'name': f'chunk_{idx}', 'data': {'text': chunk_text[:50] + '...' if len(chunk_text) > 50 else chunk_text}})}\n\n"

                entities = hanlp.extract_entities(chunk_text)
                for entity, etype, _ in entities:
                    total_entities += 1
                    yield f"data: {json.dumps({'event': 'entity', 'data': {'entity': entity, 'type': etype}})}\n\n"
                await asyncio.sleep(0.001)

                keywords = hanlp.extract_keywords(chunk_text)
                for keyword, score in keywords:
                    total_keywords += 1
                    yield f"data: {json.dumps({'event': 'keyword', 'data': {'keyword': keyword, 'score': score}})}\n\n"
                await asyncio.sleep(0.001)

                relations = hanlp.extract_relations(chunk_text)
                for subj, rel, obj, _ in relations:
                    yield f"data: {json.dumps({'event': 'relation', 'data': {'subject': subj, 'relation': rel, 'object': obj}})}\n\n"
                await asyncio.sleep(0.001)

                memcubes = generator.generate(
                    text=chunk_text,
                    mem_type=request.mem_type,
                    extract_relations=request.extract_relations,
                )
                all_memcubes.extend(memcubes)

            yield f"data: {json.dumps({'event': 'phase', 'name': 'complete', 'data': {}})}\n\n"

            memcube_dicts = [mc.to_dict() for mc in all_memcubes]
            yield f"data: {json.dumps({'event': 'result', 'data': {'memcubes': memcube_dicts, 'chunk_count': len(chunks), 'total_entities': total_entities, 'total_keywords': total_keywords}})}\n\n"

        except Exception as e:
            logger.error(f"NLP stream error: {e}", exc_info=True)
            yield f"data: {json.dumps({'event': 'error', 'detail': str(e)})}\n\n"

        yield f"data: {json.dumps({'event': 'ping', 'ts': 0})}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/nlp/health")
async def nlp_health(
    principal: Optional[AuthPrincipal] = Depends(get_current_principal),
) -> Dict[str, Any]:
    """
    Check NLP engine health status.

    Returns:
    - HanLP model loaded status
    - Model type
    - Available features
    """
    try:
        try:
            from memory_service.nlp.hanlp_engine import get_hanlp_engine
        except ImportError:
            from nlp.hanlp_engine import get_hanlp_engine

        hanlp = get_hanlp_engine()
        is_loaded = hanlp.is_loaded()

        return {
            "status": "healthy" if is_loaded else "loading",
            "model": hanlp.model,
            "loaded": is_loaded,
            "features": {
                "tokenization": True,
                "ner": True,
                "dependency_parsing": hanlp._dep_parser is not None,
                "relation_extraction": hanlp._rel_extractor is not None,
                "keyword_extraction": hanlp._keyword_extractor is not None,
            },
        }

    except Exception as e:
        logger.error(f"NLP health check error: {e}", exc_info=True)
        return {
            "status": "error",
            "error": str(e),
        }


__all__ = ["router"]
