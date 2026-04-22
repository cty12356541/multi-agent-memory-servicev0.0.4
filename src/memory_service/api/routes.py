"""
API 路由

定义所有API端点

v0.0.4 - NLP 内核驱动版本:
- 基于 NLP（HanLP）的自编排内核
- 移除 LLM 依赖
- 结构化记忆处理
"""

import logging
import uuid
import asyncio
from typing import Optional, Dict, Any, List
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from memory_service.api.schemas import (
    MinimalMemoryRequest,
    ExtendedMemoryRequest,
    MemoryWriteRequest,
    MemoryResponse,
    WriteResultSchema,
    HealthCheckResponse,
    RecallLayer as ApiRecallLayer,
)
from memory_service.domain.entities import RecallLayer as DomainRecallLayer
from memory_service.api.dependencies import (
    get_current_principal,
    get_config,
)
from memory_service.api.errors import raise_http_exception
from memory_service.core.permissions import AuthPrincipal
from memory_service.core.config import Config
from memory_service.core.security import sanitize_html


logger = logging.getLogger(__name__)

# ── Cached service instances (initialized once, reused across requests) ──
_cached_recall_service = None
_cached_embedding_adapter = None
_cache_lock = asyncio.Lock() if hasattr(__import__('asyncio'), 'Lock') else None


router = APIRouter()


class MemCubeRequest(BaseModel):
    memcube: Dict[str, Any] = Field(..., description="MemCube 数据")
    namespace: str = Field(default="default", description="命名空间")
    agent_id: str = Field(default="user", description="Agent ID")


class MemCubeResponse(BaseModel):
    success: bool = True
    mem_id: str = ""
    message: str = ""


class MemCubeRecallRequest(BaseModel):
    query: str = Field(..., description="查询字符串")
    filters: Optional[Dict[str, Any]] = Field(default=None, description="过滤器")
    limit: int = Field(default=10, description="返回数量", ge=1, le=100)
    namespace: str = Field(default="default", description="命名空间")
    agent_id: str = Field(default="user", description="Agent ID")
    layers: Optional[List[ApiRecallLayer]] = Field(
        default=None,
        description="仅查询指定存储层；为空则五层并行召回",
    )


def _api_layers_to_domain(
    api_layers: Optional[List[ApiRecallLayer]],
) -> Optional[List[DomainRecallLayer]]:
    if api_layers is None:
        return None
    return [DomainRecallLayer(layer.value) for layer in api_layers]


class MemCubeRecallResponse(BaseModel):
    success: bool = True
    memcubes: List[Dict[str, Any]] = Field(default_factory=list)
    total: int = 0
    query: str = ""


class NLPProcessRequest(BaseModel):
    text: str = Field(..., description="原始文本")
    mem_type: str = Field(default="knowledge", description="Memory type")
    extract_relations: bool = Field(default=True)


class NLPProcessResponse(BaseModel):
    success: bool = True
    memcubes: List[Dict[str, Any]] = Field(default_factory=list)
    chunk_count: int = 0
    total_entities: int = 0
    total_keywords: int = 0


class MemCubeWriteRequest(BaseModel):
    text: str = Field(..., description="原始文本")
    mem_type: str = Field(default="knowledge", description="Memory type")
    namespace: str = Field(default="default", description="命名空间")
    agent_id: str = Field(default="user", description="Agent ID")


class MemCubeReadRequest(BaseModel):
    query: str = Field(..., description="查询字符串")
    filters: Optional[Dict[str, Any]] = Field(default=None, description="过滤器")
    limit: int = Field(default=10, description="返回数量", ge=1, le=100)
    namespace: str = Field(default="default", description="命名空间")
    agent_id: str = Field(default="user", description="Agent ID")


@router.get("/health", response_model=HealthCheckResponse)
async def health_check(config: Config = Depends(get_config)):
    """
    健康检查端点

    检查所有服务的健康状态，包括 NLP 引擎
    """
    try:
        from memory_service.nlp.hanlp_engine import get_hanlp_engine
    except ImportError:
        from nlp.hanlp_engine import get_hanlp_engine

    components = {}

    try:
        hanlp = get_hanlp_engine()
        components["nlp"] = {
            "healthy": hanlp.is_loaded(),
            "status": "healthy" if hanlp.is_loaded() else "loading",
            "detail": f"HanLP model: {hanlp.model}",
        }
    except Exception as e:
        components["nlp"] = {
            "healthy": False,
            "status": "error",
            "detail": str(e),
        }

    try:
        from memory_service.stores import close_all_stores

        components["stores"] = {
            "healthy": True,
            "status": "ok",
            "detail": "Stores available",
        }
    except Exception as e:
        components["stores"] = {
            "healthy": False,
            "status": "error",
            "detail": str(e),
        }

    all_healthy = all(
        c.get("healthy", True) if isinstance(c, dict) else c for c in components.values()
    )

    return HealthCheckResponse(
        status="healthy" if all_healthy else "degraded",
        version="v0.0.4",
        timestamp=datetime.now(timezone.utc),
        components=components,
    )


@router.post("/api/v1/memory/memcube", response_model=MemCubeResponse)
async def store_memcube(
    request: MemCubeRequest,
    principal: Optional[AuthPrincipal] = Depends(get_current_principal),
):
    """
    存储 MemCube 结构化记忆（全维度写入）

    将带完整 NLP 标注的 MemCube 通过 WriteRouter 路由到所有存储维度。
    """
    try:
        from memory_service.services.write_router import WriteRouter
        from memory_service.stores import (
            get_redis_store,
            get_postgres_log_store,
            get_postgres_fact_store,
            get_qdrant_store,
            get_neo4j_store,
        )
        from nlp.memcube import MemCubeSchema, MemCubeContent

        memcube_data = request.memcube

        mem_id = memcube_data.get("mem_id", "")
        if not mem_id:
            mem_id = f"dx_{datetime.now().strftime('%Y%m%d')}_{uuid.uuid4().hex[:8]}"

        content_data = memcube_data.get("content", {})
        original_text = content_data.get("original_text", "")

        if not original_text:
            raise HTTPException(status_code=400, detail="memcube.content.original_text is required")

        # Reconstruct MemCubeSchema from request data
        mc = MemCubeSchema(
            mem_id=mem_id,
            type=memcube_data.get("type", "knowledge"),
            access_policy=memcube_data.get("access_policy", "public"),
            retention=memcube_data.get("retention", "permanent"),
            sensitivity=memcube_data.get("sensitivity", "PII_L3"),
            content=MemCubeContent(
                original_text=original_text,
                entities=content_data.get("entities", []),
                entity_types=content_data.get("entity_types", {}),
                relations=content_data.get("relations", []),
                keywords=content_data.get("keywords", []),
                summary=content_data.get("summary", ""),
                emotional=content_data.get("emotional", "neutral"),
            ),
            nlp_metadata=memcube_data.get("nlp_metadata") or {
                "importance_score": memcube_data.get("importance_score", 0.5),
            },
        )

        # Route through WriteRouter (same as /write endpoint)
        stores = {}
        _redis = get_redis_store()
        if _redis:
            stores["redis_store"] = _redis
        _pg_log = get_postgres_log_store()
        if _pg_log:
            stores["mid_term_log_store"] = _pg_log
        _pg_fact = get_postgres_fact_store()
        if _pg_fact:
            stores["postgres_fact_store"] = _pg_fact
        _qdrant = get_qdrant_store()
        if _qdrant:
            stores["qdrant_store"] = _qdrant
        _neo4j = get_neo4j_store()
        if _neo4j:
            stores["neo4j_store"] = _neo4j

        if stores:
            write_router = WriteRouter(stores=stores)
            result = await write_router.route_write(
                content=original_text,
                memcube=mc,
                metadata={
                    "namespace": request.namespace,
                    "agent_id": request.agent_id,
                    "memcube_type": mc.type,
                    "entities": mc.content.entities,
                    "keywords": mc.content.keywords,
                    "sensitivity": mc.sensitivity,
                },
            )
            target_stores = result.get("decision", {}).get("target_stores", [])
            return MemCubeResponse(
                success=True, mem_id=mem_id,
                message=f"Stored to: {', '.join(target_stores)}",
            )

        # Fallback: direct PG Log write if no stores initialized
        from memory_service.stores.mid_term.postgres_log_store import MidTermLogEvent
        pg_log = get_postgres_log_store()
        if pg_log:
            event = MidTermLogEvent(
                event_id=mem_id,
                task_id=f"task_{uuid.uuid4().hex[:12]}",
                agent_id=request.agent_id,
                event_type="memcube_store",
                content=original_text,
                metadata={
                    "namespace": request.namespace,
                    "memcube_type": mc.type,
                    "entities": mc.content.entities,
                    "keywords": mc.content.keywords,
                },
            )
            await pg_log.append(event)
            return MemCubeResponse(success=True, mem_id=mem_id, message="Stored to mid_term_log_store (fallback)")

        raise HTTPException(status_code=503, detail="No stores available")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"MemCube store error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


def _blocks_to_memcubes(blocks: list) -> list:
    """Convert MemoryBlock list to MemCube dict list for API response."""
    memcubes = []
    for block in blocks:
        memcubes.append(
            {
                "mem_id": block.title,
                "type": block.memory_type.value
                if hasattr(block.memory_type, "value")
                else str(block.memory_type),
                "content": {
                    "original_text": block.content,
                    "entities": block.metadata.get("entities", []),
                    "keywords": block.metadata.get("keywords", []),
                    "temporal": block.metadata.get("temporal"),
                    "emotional": block.metadata.get("emotional", "neutral"),
                },
                "sensitivity": block.metadata.get("sensitivity", "PII_L3"),
                "metadata": {
                    **block.metadata,
                    "reason": block.reason,
                    "confidence": block.confidence,
                    "namespace": block.namespace,
                },
            }
        )
    return memcubes


@router.post("/api/v1/memory/recall", response_model=MemCubeRecallResponse)
async def recall_memcube(
    request: MemCubeRecallRequest,
    principal: Optional[AuthPrincipal] = Depends(get_current_principal),
):
    """
    检索 MemCube 结构化记忆

    使用 ImprovedRecallServiceV2 进行 5 层并行召回。
    Service instances are cached across requests to avoid redundant initialization.
    """
    global _cached_recall_service, _cached_embedding_adapter

    # Guard: reject empty/whitespace-only queries early
    if not request.query or not request.query.strip():
        return MemCubeRecallResponse(
            success=True,
            memcubes=[],
            total=0,
            query=request.query,
        )

    try:
        domain_layers = _api_layers_to_domain(request.layers)

        # ── Try fast path first (Redis keyword + Qdrant vector only, <= 100ms target) ──
        # Skip when caller pins layers — fast path does not honor per-layer isolation.
        if (
            domain_layers is None
            and _cached_recall_service is not None
            and _cached_recall_service.redis_store
        ):
            try:
                from memory_service.services.fast_recall_service import FastRecallService
                from memory_service.domain.entities.request_context import RequestContext
                from memory_service.core.namespace import parse_namespace

                ns = parse_namespace(request.namespace)
                ctx = RequestContext.create(
                    ns.tenant_id, ns.workspace_id,
                    agent_name=request.agent_id, team_id=ns.team_id,
                )
                ctx.metadata["agent_id"] = request.agent_id

                fast_svc = FastRecallService(
                    redis_store=_cached_recall_service.redis_store,
                    qdrant_store=_cached_recall_service.qdrant_store,
                    reranker_adapter=None,
                    embedding_adapter=_cached_embedding_adapter,
                    config=_cached_recall_service.config,
                )
                if await fast_svc.is_fast_path_candidate(request.query, ctx):
                    fast_blocks = await fast_svc.fast_recall(request.query, ctx, top_k=request.limit)
                    if fast_blocks and len(fast_blocks) > 0:
                        # Verify quality: at least 1 result with decent content
                        avg_conf = sum(
                            b.metadata.get("score", 0.0) for b in fast_blocks
                            if b.metadata
                        ) / max(len(fast_blocks), 1)
                        if avg_conf >= 0.3:
                            memcubes = _blocks_to_memcubes(fast_blocks)
                            # Tag as fast path result
                            for mc in memcubes:
                                mc.get("metadata", {})["recall_path"] = "fast"
                            return MemCubeRecallResponse(
                                success=True,
                                memcubes=memcubes,
                                total=len(memcubes),
                                query=request.query,
                            )
            except Exception as fast_err:
                logger.debug(f"Fast path skipped: {fast_err}")

        # ── Use cached service if available (avoids re-creating every request) ──
        if _cached_recall_service is not None:
            memory_blocks = await _cached_recall_service.recall(
                query=request.query,
                namespace=request.namespace if hasattr(request, "namespace") else "default",
                agent_id=request.agent_id,
                layers=domain_layers,
                limit=request.limit,
                filters=request.filters,
            )
            memcubes = _blocks_to_memcubes(memory_blocks)
            return MemCubeRecallResponse(
                success=True,
                memcubes=memcubes,
                total=len(memcubes),
                query=request.query,
            )

        # ── First request: initialize and cache all services ──
        import json as _json
        import os as _os
        import time as _time

        _init_start = _time.perf_counter()

        from memory_service.services.recall_service_v2 import ImprovedRecallServiceV2
        from memory_service.stores import (
            get_redis_store,
            get_postgres_log_store,
            get_postgres_fact_store,
            get_qdrant_store,
            get_neo4j_store,
        )
        from memory_service.adapters.ollama_embedding_adapter import OllamaEmbeddingAdapter

        # Initialize stores (graceful degradation — None if unavailable)
        redis_store = get_redis_store()
        pg_log_store = get_postgres_log_store()
        pg_fact_store = get_postgres_fact_store()
        qdrant_store = get_qdrant_store()
        neo4j_store = get_neo4j_store()

        # Initialize embedding adapter with full config (cache enabled)
        embedding_adapter = None
        try:
            config_candidates = [
                _os.path.join(_os.path.dirname(__file__), "..", "..", "..", "configs", "embedding.json"),
                _os.path.join(_os.path.dirname(__file__), "..", "..", "configs", "embedding.json"),
                _os.path.join(_os.getcwd(), "configs", "embedding.json"),
            ]
            config_path = None
            for candidate in config_candidates:
                candidate = _os.path.normpath(candidate)
                if _os.path.exists(candidate):
                    config_path = candidate
                    break

            config = {}
            if config_path:
                with open(config_path, "r", encoding="utf-8") as f:
                    config = _json.load(f)

            embedding_cfg = config.get("embedding", {})
            ollama_cfg = embedding_cfg.get("available_providers", {}).get("ollama", {})
            embedding_adapter = OllamaEmbeddingAdapter({
                "base_url": ollama_cfg.get("base_url", "http://localhost:11434"),
                "model": embedding_cfg.get("model", "qllama/bge-m3:q4_k_m"),
                "dimension": embedding_cfg.get("dimension", 1024),
                "timeout_seconds": 120,
                "cache_enabled": True,
                "cache_max_size": 2048,
                "cache_ttl_seconds": 3600,
            })
        except Exception as e:
            logger.warning(f"Embedding adapter init failed: {e}")

        # Create and cache the recall service
        namespace = request.namespace if hasattr(request, "namespace") else "default"
        recall_service = ImprovedRecallServiceV2(
            redis_store=redis_store,
            postgres_log_store=pg_log_store,
            qdrant_store=qdrant_store,
            postgres_fact_store=pg_fact_store,
            neo4j_store=neo4j_store,
            embedding_adapter=embedding_adapter,
        )

        _cached_recall_service = recall_service
        _cached_embedding_adapter = embedding_adapter

        _init_ms = (_time.perf_counter() - _init_start) * 1000
        logger.info(f"Recall service initialized in {_init_ms:.0f}ms (cached for future requests)")

        # Execute recall
        memory_blocks = await recall_service.recall(
            query=request.query,
            namespace=namespace,
            agent_id=request.agent_id,
            layers=domain_layers,
            limit=request.limit,
            filters=request.filters,
        )

        memcubes = _blocks_to_memcubes(memory_blocks)

        return MemCubeRecallResponse(
            success=True,
            memcubes=memcubes,
            total=len(memcubes),
            query=request.query,
        )

    except Exception as e:
        logger.error(f"MemCube recall error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/api/v1/memory/memcube/{mem_id}", response_model=Dict[str, Any])
async def get_memcube(
    mem_id: str,
    namespace: str = "default",
    principal: Optional[AuthPrincipal] = Depends(get_current_principal),
):
    """
    获取单个 MemCube
    """
    try:
        from memory_service.stores import get_postgres_log_store

        postgres_log_store = get_postgres_log_store()
        if postgres_log_store:
            event = await postgres_log_store.get_by_id(mem_id)
            if event:
                event_meta = event.metadata or {}
                return {
                    "success": True,
                    "memcube": {
                        "mem_id": event.event_id,
                        "type": event_meta.get("memcube_type", "knowledge"),
                        "content": {
                            "original_text": event.content,
                            "entities": event_meta.get("entities", []),
                            "keywords": event_meta.get("keywords", []),
                            "temporal": None,
                            "emotional": "neutral",
                        },
                        "sensitivity": event_meta.get("sensitivity", "PII_L3"),
                    },
                }

        raise HTTPException(status_code=404, detail="MemCube not found")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"MemCube get error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/api/v1/memory/memcube/{mem_id}", response_model=MemCubeResponse)
async def delete_memcube(
    mem_id: str,
    namespace: str = "default",
    principal: Optional[AuthPrincipal] = Depends(get_current_principal),
):
    """
    删除 MemCube（全维度删除）

    并行清理所有 5 个存储维度中的数据。
    """
    try:
        import asyncio

        deleted_stores = []

        async def _delete_from_all_stores():
            tasks = []

            # PG Log
            async def _del_pg_log():
                from memory_service.stores import get_postgres_log_store
                store = get_postgres_log_store()
                if store:
                    ok = await store.delete_by_id(mem_id)
                    if ok:
                        deleted_stores.append("mid_term_log_store")

            # PG Facts
            async def _del_pg_facts():
                from memory_service.stores import get_postgres_fact_store
                store = get_postgres_fact_store()
                if store:
                    try:
                        facts = await store.query("facts", {"fact_id": mem_id}, limit=1)
                        if not facts:
                            facts = await store.execute_sql(
                                "SELECT fact_id FROM facts WHERE fact_id LIKE %s LIMIT 10",
                                [f"fact_{mem_id}%"],
                            )
                        for f in facts:
                            fid = f.get("fact_id", "")
                            if fid:
                                await store.delete("facts", fid)
                                deleted_stores.append("postgres_fact_store")
                    except Exception:
                        pass

            # Redis
            async def _del_redis():
                from memory_service.stores import get_redis_store
                store = get_redis_store()
                if store:
                    try:
                        await store.delete(mem_id)
                        deleted_stores.append("redis_store")
                    except Exception:
                        pass

            # Qdrant
            async def _del_qdrant():
                from memory_service.stores import get_qdrant_store
                store = get_qdrant_store()
                if store:
                    try:
                        await store.delete(mem_id)
                        deleted_stores.append("qdrant_store")
                    except Exception:
                        pass

            # Neo4j
            async def _del_neo4j():
                from memory_service.stores import get_neo4j_store
                store = get_neo4j_store()
                if store:
                    try:
                        count = await store.delete_relationships_by_source(mem_id, namespace)
                        if count > 0:
                            deleted_stores.append("neo4j_store")
                    except Exception:
                        pass

            tasks = [_del_pg_log(), _del_pg_facts(), _del_redis(), _del_qdrant(), _del_neo4j()]
            await asyncio.gather(*tasks, return_exceptions=True)

        await _delete_from_all_stores()

        if deleted_stores:
            return MemCubeResponse(
                success=True, mem_id=mem_id,
                message=f"Deleted from: {', '.join(deleted_stores)}",
            )

        raise HTTPException(status_code=404, detail="MemCube not found")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"MemCube delete error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/api/v1/memory/write", response_model=WriteResultSchema)
async def write_memory(
    request: MemoryWriteRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """
    写入记忆 (生成 MemCube)

    将内容存储到多层记忆系统，同时生成 NLP 标注
    """
    try:
        from memory_service.nlp.structured_memory_generator import StructuredMemoryGenerator
    except ImportError:
        from nlp.structured_memory_generator import StructuredMemoryGenerator
    from memory_service.services.write_router import WriteRouter
    from memory_service.stores import (
        get_redis_store,
        get_postgres_log_store,
        get_postgres_fact_store,
        get_qdrant_store,
        get_neo4j_store,
    )
    from memory_service.stores.mid_term.postgres_log_store import MidTermLogEvent

    generator = StructuredMemoryGenerator()

    sanitized_content = sanitize_html(request.content)

    # Reject oversized payloads (>1MB) to prevent NLP processing hang
    MAX_CONTENT_LENGTH = 1024 * 1024  # 1MB
    if len(sanitized_content) > MAX_CONTENT_LENGTH:
        raise HTTPException(
            status_code=413,
            detail=f"Content too large: {len(sanitized_content)} bytes exceeds {MAX_CONTENT_LENGTH} byte limit",
        )

    effective_mem_type = request.mem_type or (
        request.memory_type.value if request.memory_type else "knowledge"
    )

    _api_t0 = asyncio.get_event_loop().time()
    memcubes = generator.generate(
        text=sanitized_content,
        mem_type=effective_mem_type,
        extract_relations=True,
    )
    _api_t_nlp = asyncio.get_event_loop().time()

    if not memcubes:
        raise HTTPException(status_code=500, detail="Failed to generate MemCube")

    primary_memcube = memcubes[0]
    mem_id = primary_memcube.mem_id

    routed = False
    target_stores_info = []
    try:
        stores = {}
        _redis = get_redis_store()
        if _redis:
            stores["redis_store"] = _redis
        _pg_log = get_postgres_log_store()
        if _pg_log:
            stores["mid_term_log_store"] = _pg_log
        _pg_fact = get_postgres_fact_store()
        if _pg_fact:
            stores["postgres_fact_store"] = _pg_fact
        _qdrant = get_qdrant_store()
        if _qdrant:
            stores["qdrant_store"] = _qdrant
        _neo4j = get_neo4j_store()
        if _neo4j:
            stores["neo4j_store"] = _neo4j

        if stores:
            write_router = WriteRouter(stores=stores)
            # Route ALL chunks through the write router
            all_route_results = []
            for chunk_idx, chunk_memcube in enumerate(memcubes):
                chunk_text = chunk_memcube.content.original_text
                try:
                    chunk_result = await write_router.route_write(
                        content=chunk_text,
                        memcube=chunk_memcube,
                        metadata={
                            "namespace": request.namespace,
                            "agent_id": request.agent_id,
                            "memcube_type": chunk_memcube.type,
                            "entities": chunk_memcube.content.entities,
                            "keywords": chunk_memcube.content.keywords,
                            "sensitivity": chunk_memcube.sensitivity,
                            "parent_doc_id": primary_memcube.nlp_metadata.get("parent_doc_id", "") if primary_memcube.nlp_metadata else "",
                            "chunk_index": chunk_idx,
                            "total_chunks": len(memcubes),
                        },
                    )
                    all_route_results.append(chunk_result)
                    logger.info(
                        "Chunk %d/%d routed: mem_id=%s zones=%s",
                        chunk_idx + 1, len(memcubes),
                        chunk_memcube.mem_id,
                        chunk_result.get("decision", {}).get("target_stores", []),
                    )
                except Exception as chunk_err:
                    logger.warning(
                        "Chunk %d/%d write failed (non-blocking): %s",
                        chunk_idx + 1, len(memcubes), chunk_err,
                    )

            routed = any(r.get("success") for r in all_route_results)
            target_stores_info = []
            for r in all_route_results:
                target_stores_info.extend(r.get("decision", {}).get("target_stores", []))
            target_stores_info = list(set(target_stores_info))

            if len(memcubes) > 1:
                logger.info(
                    "Long text stats: %d chunks, %d successfully routed, stores used: %s",
                    len(memcubes),
                    sum(1 for r in all_route_results if r.get("success")),
                    target_stores_info,
                )

            _api_t_stores = asyncio.get_event_loop().time()
            logger.info(
                "[PROFILE write_api] nlp=%.1fms stores=%.1fms total=%.1fms chunks=%d",
                (_api_t_nlp - _api_t0) * 1000,
                (_api_t_stores - _api_t_nlp) * 1000,
                (_api_t_stores - _api_t0) * 1000,
                len(memcubes),
            )
    except Exception as e:
        logger.warning("WriteRouter failed, falling back to PG-Mid only: %s", e, exc_info=True)

    if not routed:
        pg_log = stores.get("mid_term_log_store")
        if pg_log is None:
            pg_log = get_postgres_log_store()
        if pg_log:
            event = MidTermLogEvent(
                event_id=mem_id,
                task_id=f"task_{uuid.uuid4().hex[:12]}",
                agent_id=request.agent_id,
                event_type="memory_write",
                content=sanitized_content,
                metadata={
                    "namespace": request.namespace,
                    "memcube_type": primary_memcube.type,
                    "entities": primary_memcube.content.entities,
                    "keywords": primary_memcube.content.keywords,
                    "sensitivity": primary_memcube.sensitivity,
                },
            )
            await pg_log.append(event)
        target_stores_info = ["mid_term_log_store"]

    stores_display = ", ".join(target_stores_info) if target_stores_info else "unknown"
    content_msg = f"已保存并分析: {sanitized_content[:50]}... [路由: {stores_display}]"

    # Build NLP details from primary MemCube
    mc = primary_memcube
    mc_content = mc.content
    mc_meta = mc.nlp_metadata or {}
    importance = mc_meta.get("importance_score", None)

    # Build routing_details: what each dimension stored
    routing_details = {}
    if "qdrant_store" in target_stores_info:
        routing_details["qdrant_store"] = {
            "description": "语义向量",
            "what_stored": "原文 + 向量嵌入 + 实体 + 关键词",
            "entities": mc_content.entities or [],
            "entity_types": mc_content.entity_types or {},
            "keywords": mc_content.keywords or [],
        }
    if "mid_term_log_store" in target_stores_info:
        routing_details["mid_term_log_store"] = {
            "description": "中期日志",
            "what_stored": "原文 + 全部NLP标注",
        }
    if "postgres_fact_store" in target_stores_info:
        facts = []
        for rel_str in (mc_content.relations or []):
            parts = rel_str.split("->")
            if len(parts) == 3:
                facts.append({"subject": parts[0], "predicate": parts[1], "object": parts[2]})
        routing_details["postgres_fact_store"] = {
            "description": "关系事实(SPO三元组)",
            "what_stored": "主语-谓语-宾语三元组",
            "triples": facts,
        }
    if "neo4j_store" in target_stores_info:
        nodes = [
            {"name": e, "type": (mc_content.entity_types or {}).get(e, "UNKNOWN")}
            for e in (mc_content.entities or [])
        ]
        routing_details["neo4j_store"] = {
            "description": "实体关系图",
            "what_stored": "实体节点 + 关系边",
            "nodes": nodes,
            "edges": mc_content.relations or [],
        }
    if "redis_store" in target_stores_info:
        routing_details["redis_store"] = {
            "description": "短期缓存",
            "what_stored": "原文 + 倒排索引",
        }

    return WriteResultSchema(
        success=True,
        content=content_msg,
        block_id=mem_id,
        trace_id=f"trace_{uuid.uuid4().hex[:12]}",
        latency_ms=0,
        nlp_entities=mc_content.entities or [],
        nlp_entity_types=mc_content.entity_types or {},
        nlp_keywords=mc_content.keywords or [],
        nlp_relations=mc_content.relations or [],
        importance_score=importance,
        emotional=mc_content.emotional,
        routing_details=routing_details,
    )


@router.post("/api/v1/memory/read", response_model=MemCubeRecallResponse)
async def read_memory(
    request: MemCubeReadRequest,
    principal: Optional[AuthPrincipal] = Depends(get_current_principal),
):
    """
    读取记忆 (返回 MemCube 列表)

    使用 NLP 处理查询并检索匹配的 MemCube
    """
    recall_request = MemCubeRecallRequest(
        query=request.query,
        filters=request.filters,
        limit=request.limit,
        namespace=request.namespace,
        agent_id=request.agent_id,
    )
    return await recall_memcube(recall_request, principal)


class MemoryStreamRequest(BaseModel):
    agent_name: str = Field(default="admin-debugger", description="Agent名称")
    request: str = Field(..., description="请求文本")
    workspace_id: str = Field(default="default", description="工作空间ID")
    session_id: str = Field(default="", description="会话ID")
    write_back: bool = Field(default=False, description="是否回写")
    dry_run: bool = Field(default=False, description="试运行模式")


@router.post("/api/v1/memory/stream")
async def memory_stream(
    body: MemoryStreamRequest,
    principal: Optional[AuthPrincipal] = Depends(get_current_principal),
):
    """
    流式记忆处理端点 (SSE)

    用于管理端流式探针，实时推送处理阶段和结果。
    """
    import asyncio
    import json as _json

    async def generate():
        try:
            yield f"data: {_json.dumps({'event': 'phase', 'name': 'init', 'data': {'agent_name': body.agent_name, 'workspace_id': body.workspace_id}})}\n\n"
            await asyncio.sleep(0.01)

            yield f"data: {_json.dumps({'event': 'phase', 'name': 'nlp_analysis', 'data': {'text_length': len(body.request)}})}\n\n"

            memcubes = []
            try:
                from memory_service.nlp.structured_memory_generator import StructuredMemoryGenerator

                generator = StructuredMemoryGenerator()
                memcubes = generator.generate(
                    text=body.request,
                    mem_type="knowledge",
                    extract_relations=True,
                )

                for idx, mc in enumerate(memcubes):
                    mc_dict = mc.to_dict()
                    entities = mc_dict.get("content", {}).get("entities", [])
                    for entity in entities:
                        yield f"data: {_json.dumps({'event': 'phase', 'name': 'entity', 'data': {'entity': entity}})}\n\n"
                        await asyncio.sleep(0.001)

                    yield f"data: {_json.dumps({'event': 'phase', 'name': f'memcube_{idx}', 'data': {'mem_id': mc_dict.get('mem_id', ''), 'type': mc_dict.get('type', '')}})}\n\n"
                    await asyncio.sleep(0.01)
            except Exception as nlp_err:
                logger.warning(f"NLP processing failed in stream: {nlp_err}")

            yield f"data: {_json.dumps({'event': 'phase', 'name': 'routing', 'data': {}})}\n\n"
            await asyncio.sleep(0.01)

            if not body.dry_run and memcubes:
                from memory_service.services.write_router import WriteRouter
                from memory_service.stores import (
                    get_redis_store,
                    get_postgres_log_store,
                    get_postgres_fact_store,
                    get_qdrant_store,
                    get_neo4j_store,
                )

                # Route ALL chunks through WriteRouter (parallel, same as /write)
                stores = {}
                _redis = get_redis_store()
                if _redis:
                    stores["redis_store"] = _redis
                _pg_log = get_postgres_log_store()
                if _pg_log:
                    stores["mid_term_log_store"] = _pg_log
                _pg_fact = get_postgres_fact_store()
                if _pg_fact:
                    stores["postgres_fact_store"] = _pg_fact
                _qdrant = get_qdrant_store()
                if _qdrant:
                    stores["qdrant_store"] = _qdrant
                _neo4j = get_neo4j_store()
                if _neo4j:
                    stores["neo4j_store"] = _neo4j

                if stores:
                    write_router = WriteRouter(stores=stores)
                    for mc in memcubes:
                        try:
                            mc_dict = mc.to_dict()
                            await write_router.route_write(
                                content=mc_dict.get("content", {}).get("original_text", ""),
                                memcube=mc,
                                metadata={
                                    "namespace": body.workspace_id,
                                    "agent_id": body.agent_name,
                                    "memcube_type": mc_dict.get("type", "knowledge"),
                                    "entities": mc_dict.get("content", {}).get("entities", []),
                                    "keywords": mc_dict.get("content", {}).get("keywords", []),
                                },
                            )
                        except Exception as chunk_err:
                            logger.warning("Stream chunk write failed: %s", chunk_err)
                    yield f"data: {_json.dumps({'event': 'phase', 'name': 'written', 'data': {'store': 'all_dimensions'}})}\n\n"
                else:
                    # Fallback: PG Log only
                    from memory_service.stores import get_postgres_log_store
                    from memory_service.stores.mid_term.postgres_log_store import MidTermLogEvent
                    postgres_log_store = get_postgres_log_store()
                    if postgres_log_store:
                        primary = memcubes[0]
                        primary_dict = primary.to_dict()
                        event = MidTermLogEvent(
                            event_id=primary_dict.get("mem_id", f"dx_{uuid.uuid4().hex[:8]}"),
                            task_id=f"task_{uuid.uuid4().hex[:12]}",
                            agent_id=body.agent_name,
                            event_type="memory_stream_write",
                            content=body.request,
                            metadata={
                                "namespace": body.workspace_id,
                                "memcube_type": primary_dict.get("type", "knowledge"),
                                "entities": primary_dict.get("content", {}).get("entities", []),
                                "keywords": primary_dict.get("content", {}).get("keywords", []),
                            },
                        )
                        await postgres_log_store.append(event)
                        yield f"data: {_json.dumps({'event': 'phase', 'name': 'written', 'data': {'store': 'mid_term_log_store'}})}\n\n"

            answer_text = f"已处理 {len(memcubes)} 个 MemCube" if memcubes else "未生成 MemCube"
            yield f"data: {_json.dumps({'event': 'answer', 'text': answer_text})}\n\n"
            await asyncio.sleep(0.01)

            yield f"data: {_json.dumps({'event': 'final', 'response': {'answer': answer_text}})}\n\n"

        except Exception as e:
            logger.error(f"Memory stream error: {e}", exc_info=True)
            yield f"data: {_json.dumps({'event': 'error', 'detail': str(e), 'error_type': type(e).__name__})}\n\n"
            yield f"data: {_json.dumps({'event': 'final', 'response': {'answer': '', 'error': str(e)}})}\n\n"

        yield f"data: {_json.dumps({'event': 'ping', 'ts': int(asyncio.get_event_loop().time() * 1000)})}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/api/v1/memory/history")
async def get_memory_history(
    namespace: str,
    agent_id: str,
    limit: int = 20,
    offset: int = 0,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """查询中期记忆历史（日志事件）。"""
    from memory_service.stores import get_postgres_log_store

    if not principal.has_permission(f"tk_read:{namespace}"):
        raise_http_exception(
            status_code=status.HTTP_403_FORBIDDEN,
            message="Permission denied",
            detail=f"Read access required for namespace: {namespace}",
        )

    postgres_log_store = get_postgres_log_store()
    if not postgres_log_store:
        return {"success": True, "count": 0, "items": []}

    events = await postgres_log_store.query(
        filters={"agent_id": agent_id},
        limit=limit,
        offset=offset,
        order_by="timestamp DESC",
    )
    return {
        "success": True,
        "count": len(events),
        "items": [event.to_dict() for event in events],
    }


@router.get("/api/v1/memory/{memory_id}")
async def get_memory_by_id(
    memory_id: str,
    namespace: str,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """按 ID 查询单条中期记忆事件。"""
    from memory_service.stores import get_postgres_log_store

    if not principal.has_permission(f"tk_read:{namespace}"):
        raise_http_exception(
            status_code=status.HTTP_403_FORBIDDEN,
            message="Permission denied",
            detail=f"Read access required for namespace: {namespace}",
        )

    postgres_log_store = get_postgres_log_store()
    if not postgres_log_store:
        raise HTTPException(status_code=503, detail="Postgres store not available")

    event = await postgres_log_store.get_by_id(memory_id)
    if not event:
        raise HTTPException(status_code=404, detail="Memory not found")

    return {"success": True, "item": event.to_dict()}


@router.delete("/api/v1/memory/{memory_id}")
async def delete_memory_by_id(
    memory_id: str,
    namespace: str,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """按 ID 删除记忆事件（全维度并行删除）。"""
    if not principal.has_permission(f"tk_write:{namespace}"):
        raise_http_exception(
            status_code=status.HTTP_403_FORBIDDEN,
            message="Permission denied",
            detail=f"Write access required for namespace: {namespace}",
        )

    import asyncio

    deleted_stores = []

    async def _del_pg_log():
        from memory_service.stores import get_postgres_log_store
        store = get_postgres_log_store()
        if store:
            ok = await store.delete_by_id(memory_id)
            if ok:
                deleted_stores.append("mid_term_log_store")

    async def _del_pg_facts():
        from memory_service.stores import get_postgres_fact_store
        store = get_postgres_fact_store()
        if store:
            try:
                facts = await store.execute_sql(
                    "SELECT fact_id FROM facts WHERE fact_id LIKE %s LIMIT 10",
                    [f"fact_{memory_id}%"],
                )
                for f in facts:
                    fid = f.get("fact_id", "")
                    if fid:
                        await store.delete("facts", fid)
                        deleted_stores.append("postgres_fact_store")
            except Exception:
                pass

    async def _del_redis():
        from memory_service.stores import get_redis_store
        store = get_redis_store()
        if store:
            try:
                await store.delete(memory_id)
                deleted_stores.append("redis_store")
            except Exception:
                pass

    async def _del_qdrant():
        from memory_service.stores import get_qdrant_store
        store = get_qdrant_store()
        if store:
            try:
                await store.delete(memory_id)
                deleted_stores.append("qdrant_store")
            except Exception:
                pass

    async def _del_neo4j():
        from memory_service.stores import get_neo4j_store
        store = get_neo4j_store()
        if store:
            try:
                count = await store.delete_relationships_by_source(memory_id, namespace)
                if count > 0:
                    deleted_stores.append("neo4j_store")
            except Exception:
                pass

    await asyncio.gather(
        _del_pg_log(), _del_pg_facts(), _del_redis(), _del_qdrant(), _del_neo4j(),
        return_exceptions=True,
    )

    if not deleted_stores:
        raise HTTPException(status_code=404, detail="Memory not found")

    return {"success": True, "deleted_id": memory_id, "stores_cleaned": deleted_stores}


__all__ = ["router"]
