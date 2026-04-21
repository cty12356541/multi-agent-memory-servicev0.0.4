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
)
from memory_service.api.dependencies import (
    get_current_principal,
    get_config,
)
from memory_service.api.errors import raise_http_exception
from memory_service.core.permissions import AuthPrincipal
from memory_service.core.config import Config


logger = logging.getLogger(__name__)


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
        c.get("healthy", True) if isinstance(c, dict) else c
        for c in components.values()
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
    存储 MemCube 结构化记忆

    将带完整 NLP 标注的 MemCube 存储到记忆系统
    """
    try:
        from memory_service.stores.mid_term.postgres_log_store import PostgresMidTermLogStore
        from memory_service.stores import get_postgres_log_store
        from memory_service.domain.entities import MidTermLogEvent

        memcube_data = request.memcube

        mem_id = memcube_data.get("mem_id", "")
        if not mem_id:
            mem_id = f"dx_{datetime.now().strftime('%Y%m%d')}_{uuid.uuid4().hex[:8]}"

        content = memcube_data.get("content", {})
        original_text = content.get("original_text", "")

        if not original_text:
            raise HTTPException(status_code=400, detail="memcube.content.original_text is required")

        postgres_log_store = get_postgres_log_store()
        if postgres_log_store:
            event = MidTermLogEvent(
                event_id=mem_id,
                task_id=f"task_{uuid.uuid4().hex[:12]}",
                agent_id=request.agent_id,
                event_type="memcube_store",
                content=original_text,
                metadata={
                    "namespace": request.namespace,
                    "memcube_type": memcube_data.get("type", "knowledge"),
                    "entities": content.get("entities", []),
                    "keywords": content.get("keywords", []),
                    "sensitivity": memcube_data.get("sensitivity", "PII_L3"),
                },
            )
            await postgres_log_store.append(event)

        return MemCubeResponse(
            success=True,
            mem_id=mem_id,
            message="MemCube stored successfully"
        )

    except Exception as e:
        logger.error(f"MemCube store error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/api/v1/memory/recall", response_model=MemCubeRecallResponse)
async def recall_memcube(
    request: MemCubeRecallRequest,
    principal: Optional[AuthPrincipal] = Depends(get_current_principal),
):
    """
    检索 MemCube 结构化记忆

    使用查询和过滤器检索匹配的 MemCube
    """
    try:
        try:
            from memory_service.nlp.query_processor import QueryProcessor
            from memory_service.nlp.post_processor import PostProcessor
        except ImportError:
            from nlp.query_processor import QueryProcessor
            from nlp.post_processor import PostProcessor
        from memory_service.stores import get_postgres_log_store

        processor = QueryProcessor()
        post_processor = PostProcessor()

        processed_query = processor.process(request.query)

        filters = request.filters or {}
        if processed_query.get("filters"):
            filters.update(processed_query["filters"])

        entities = processed_query.get("entities", [])
        keywords = []
        if processed_query.get("rewritten"):
            keywords = processed_query["rewritten"].split(" OR ")[:5]

        all_results = []

        postgres_log_store = get_postgres_log_store()
        if postgres_log_store:
            log_events = await postgres_log_store.query(
                filters={"agent_id": request.agent_id},
                limit=request.limit * 2,
                order_by="timestamp DESC",
            )

            for event in log_events:
                event_meta = event.metadata or {}
                event_entities = event_meta.get("entities", [])

                if entities:
                    if not any(e in event_entities for e in entities):
                        continue

                all_results.append({
                    "mem_id": event.event_id,
                    "type": event_meta.get("memcube_type", "knowledge"),
                    "content": {
                        "original_text": event.content,
                        "entities": event_entities,
                        "keywords": event_meta.get("keywords", []),
                        "temporal": None,
                        "emotional": "neutral",
                    },
                    "sensitivity": event_meta.get("sensitivity", "PII_L3"),
                    "metadata": event_meta,
                })

        processed_results = post_processor.process(all_results)[:request.limit]

        return MemCubeRecallResponse(
            success=True,
            memcubes=processed_results,
            total=len(processed_results),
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
                    }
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
    删除 MemCube
    """
    try:
        from memory_service.stores import get_postgres_log_store

        postgres_log_store = get_postgres_log_store()
        if postgres_log_store:
            deleted = await postgres_log_store.delete_by_id(mem_id)
            if deleted:
                return MemCubeResponse(
                    success=True,
                    mem_id=mem_id,
                    message="MemCube deleted successfully"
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
    from memory_service.domain.entities import MidTermLogEvent

    generator = StructuredMemoryGenerator()

    effective_mem_type = request.mem_type or (request.memory_type.value if request.memory_type else "knowledge")

    memcubes = generator.generate(
        text=request.content,
        mem_type=effective_mem_type,
        extract_relations=True,
    )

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
            route_result = await write_router.route_write(
                content=request.content,
                memcube=primary_memcube,
                metadata={
                    "namespace": request.namespace,
                    "agent_id": request.agent_id,
                    "memcube_type": primary_memcube.type,
                    "entities": primary_memcube.content.entities,
                    "keywords": primary_memcube.content.keywords,
                    "sensitivity": primary_memcube.sensitivity,
                },
            )
            if route_result.get("success"):
                routed = True
                decision = route_result.get("decision", {})
                target_stores_info = decision.get("target_stores", [])
                logger.info(
                    "WriteRouter succeeded: mem_id=%s, targets=%s",
                    mem_id,
                    target_stores_info,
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
                content=request.content,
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
    content_msg = f"已保存并分析: {request.content[:50]}... [路由: {stores_display}]"

    return WriteResultSchema(
        success=True,
        content=content_msg,
        block_id=mem_id,
        trace_id=f"trace_{uuid.uuid4().hex[:12]}",
        latency_ms=0,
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

            yield f"data: {_json.dumps({'event': 'phase', 'name': 'routing', 'data': {}})}\n\n"
            await asyncio.sleep(0.01)

            if not body.dry_run and memcubes:
                from memory_service.stores import get_postgres_log_store
                from memory_service.domain.entities import MidTermLogEvent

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
    """按 ID 删除中期记忆事件。"""
    from memory_service.stores import get_postgres_log_store

    if not principal.has_permission(f"tk_write:{namespace}"):
        raise_http_exception(
            status_code=status.HTTP_403_FORBIDDEN,
            message="Permission denied",
            detail=f"Write access required for namespace: {namespace}",
        )

    postgres_log_store = get_postgres_log_store()
    if not postgres_log_store:
        raise HTTPException(status_code=503, detail="Postgres store not available")

    deleted = await postgres_log_store.delete_by_id(memory_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Memory not found")

    return {"success": True, "deleted_id": memory_id}


__all__ = ["router"]
