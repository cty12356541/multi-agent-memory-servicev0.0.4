"""
API 路由

定义所有API端点
"""

import logging
from typing import Optional
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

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


# ==================== 路由器 ====================

router = APIRouter()


# ==================== Chat (用户前端) ====================

class ChatQueryRequest(BaseModel):
    """用户前端聊天请求"""
    agent_name: str = "web-user"
    request: str
    workspace_id: str = "default"
    session_id: Optional[str] = None
    write_back: bool = True
    dry_run: bool = False


@router.post("/api/v1/chat/query")
async def chat_query(
    request: ChatQueryRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """
    用户前端聊天查询 (同步模式)

    前端 chatStream 的 fallback 端点。
    """
    from memory_service.main import get_orchestrator

    orchestrator = get_orchestrator()

    query = request.request
    agent_name = request.agent_name
    workspace_id = request.workspace_id
    namespace = f"{workspace_id}/{agent_name}"

    if not query:
        raise HTTPException(status_code=400, detail="request field is required")

    try:
        result = await orchestrator.process_request(
            query=query,
            namespace=namespace,
            agent_id=agent_name,
        )

        # 转换为前端 MemoryResponse 格式
        memory_blocks = []
        for mem in result.get("memories", []):
            memory_blocks.append({
                "title": mem.get("block_id", "")[:8] if isinstance(mem, dict) else "",
                "memory_type": mem.get("layer", "") if isinstance(mem, dict) else "",
                "reason": "recall" if result.get("route") == "fast" else "standard_recall",
                "namespace": namespace,
                "confidence": 0.9 if result.get("route") == "fast" else 0.75,
            })

        return {
            "request_id": result.get("trace_id", ""),
            "answer": result.get("content", ""),
            "memory_blocks": memory_blocks,
            "writes": [],
            "trace": {
                "timing_ms": {"total": result.get("latency_ms", 0)},
                "degradation_info": [],
                "degradation_reasons": [],
                "write_actions": [],
                "error_message": None,
            },
            "execution_details": {
                "request_text": query,
                "request_type": result.get("method", "unknown"),
                "plan_reasoning": f"routed via {result.get('route', 'standard')} path",
                "read_layers": {},
                "write_targets": {},
                "planned_recall_layers": [],
                "planned_write_targets": [],
                "memory_titles": [mb["title"] for mb in memory_blocks],
                "write_summaries": [],
            },
        }

    except Exception as e:
        logger.error(f"Chat query error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ==================== 健康检查 ====================

@router.get("/health", response_model=HealthCheckResponse)
async def health_check(config: Config = Depends(get_config)):
    """
    健康检查端点

    检查所有服务的健康状态
    """
    from memory_service.main import get_orchestrator

    orchestrator = get_orchestrator()

    health_status = await orchestrator.health_check()

    # 判断整体状态
    all_healthy = all(
        h.get("healthy", True) if isinstance(h, dict) else h
        for h in health_status.values()
    )

    return HealthCheckResponse(
        status="healthy" if all_healthy else "degraded",
        version="v0.0.3",
        timestamp=datetime.now(timezone.utc),
        components=health_status,
    )


# ==================== 记忆服务 ====================

@router.get("/api/v1/memory/history")
async def get_memory_history(
    namespace: str,
    agent_id: str,
    limit: int = 20,
    offset: int = 0,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """查询中期记忆历史（日志事件）。"""
    from memory_service.main import get_orchestrator

    if not principal.has_permission(f"tk_read:{namespace}"):
        raise_http_exception(
            status_code=status.HTTP_403_FORBIDDEN,
            message="Permission denied",
            detail=f"Read access required for namespace: {namespace}",
        )

    orchestrator = get_orchestrator()
    events = await orchestrator.postgres_log_store.query(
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
    from memory_service.main import get_orchestrator

    if not principal.has_permission(f"tk_read:{namespace}"):
        raise_http_exception(
            status_code=status.HTTP_403_FORBIDDEN,
            message="Permission denied",
            detail=f"Read access required for namespace: {namespace}",
        )

    orchestrator = get_orchestrator()
    event = await orchestrator.postgres_log_store.get_by_id(memory_id)
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found")

    return {"success": True, "item": event.to_dict()}


@router.delete("/api/v1/memory/{memory_id}")
async def delete_memory_by_id(
    memory_id: str,
    namespace: str,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """按 ID 删除中期记忆事件。"""
    from memory_service.main import get_orchestrator

    if not principal.has_permission(f"tk_write:{namespace}"):
        raise_http_exception(
            status_code=status.HTTP_403_FORBIDDEN,
            message="Permission denied",
            detail=f"Write access required for namespace: {namespace}",
        )

    orchestrator = get_orchestrator()
    deleted = await orchestrator.postgres_log_store.delete_by_id(memory_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found")

    return {"success": True, "deleted_id": memory_id}

@router.post("/api/v1/memory", response_model=MemoryResponse)
async def query_memory(
    request: MinimalMemoryRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """
    基础记忆查询

    极速通道: 简单问题 ≤100ms 响应
    标准通道: 复杂问题 ≤1500ms P95 响应
    """
    from memory_service.main import get_orchestrator

    orchestrator = get_orchestrator()

    # 检查权限
    if not principal.has_permission(f"tk_read:{request.namespace}"):
        raise_http_exception(
            status_code=status.HTTP_403_FORBIDDEN,
            message="Permission denied",
            detail=f"Read access required for namespace: {request.namespace}",
        )

    try:
        # 调用编排器
        result = await orchestrator.process_request(
            query=request.query,
            namespace=request.namespace,
            agent_id=request.agent_id,
        )

        return MemoryResponse(**result)

    except Exception as e:
        logger.error(f"Memory query error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        )


@router.post("/api/v1/memory/extended", response_model=MemoryResponse)
async def query_memory_extended(
    request: ExtendedMemoryRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """
    扩展记忆查询

    支持更多参数:
    - 指定请求类型
    - 指定召回层级
    - 过滤条件
    - 返回数量限制
    """
    from memory_service.main import get_orchestrator

    orchestrator = get_orchestrator()

    # 检查权限
    if not principal.has_permission(f"tk_read:{request.namespace}"):
        raise_http_exception(
            status_code=status.HTTP_403_FORBIDDEN,
            message="Permission denied",
        )

    try:
        # 调用编排器
        result = await orchestrator.process_request(
            query=request.query,
            namespace=request.namespace,
            agent_id=request.agent_id,
            request_type=request.request_type,
        )

        # 如果指定了limit，裁剪结果
        if request.limit and request.limit < len(result.get("memories", [])):
            result["memories"] = result["memories"][:request.limit]
            result["memory_count"] = len(result["memories"])

        return MemoryResponse(**result)

    except Exception as e:
        logger.error(f"Extended memory query error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        )


@router.post("/api/v1/memory/stream")
async def query_memory_stream(
    request: MinimalMemoryRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """
    流式记忆查询

    使用 Server-Sent Events (SSE) 流式返回结果
    """
    from memory_service.main import get_orchestrator

    orchestrator = get_orchestrator()

    # 检查权限
    if not principal.has_permission(f"tk_read:{request.namespace}"):
        raise_http_exception(
            status_code=status.HTTP_403_FORBIDDEN,
            message="Permission denied",
        )

    async def stream_generator():
        """生成SSE流"""
        try:
            # 调用编排器
            result = await orchestrator.process_request(
                query=request.query,
                namespace=request.namespace,
                agent_id=request.agent_id,
            )

            # 发送结果
            yield f"data: {result['content']}\n\n"

        except Exception as e:
            logger.error(f"Stream error: {e}")
            yield f"event: error\ndata: {str(e)}\n\n"

    return StreamingResponse(
        stream_generator(),
        media_type="text/event-stream",
    )


@router.post("/api/v1/memory/write", response_model=WriteResultSchema)
async def write_memory(
    request: MemoryWriteRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    """
    写入记忆

    将内容存储到多层记忆系统
    """
    from memory_service.main import get_orchestrator

    orchestrator = get_orchestrator()

    # 检查权限
    if not principal.has_permission(f"tk_write:{request.namespace}"):
        raise_http_exception(
            status_code=status.HTTP_403_FORBIDDEN,
            message="Permission denied",
        )

    try:
        # 构建写入查询
        query = f"记住: {request.content}"

        # 调用编排器
        result = await orchestrator.process_request(
            query=query,
            namespace=request.namespace,
            agent_id=request.agent_id,
        )

        return WriteResultSchema(
            success=result.get("success", False),
            content=result.get("content", ""),
            block_id=result.get("block_id"),
            trace_id=result.get("trace_id"),
            latency_ms=result.get("latency_ms"),
        )

    except Exception as e:
        logger.error(f"Memory write error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        )


# ==================== 测试端点 ====================

@router.post("/api/v1/test/fast-path")
async def test_fast_path(
    query: str = "用户问了什么?",
):
    """
    测试极速通道

    用于验证极速通道是否正常工作
    """
    from memory_service.main import get_orchestrator

    orchestrator = get_orchestrator()

    result = await orchestrator.process_request(
        query=query,
        namespace="test/default",
        agent_id="test_agent",
    )

    return {
        "query": query,
        "route": result.get("route"),
        "latency_ms": result.get("latency_ms"),
        "fast_path_used": result.get("route") == "fast",
    }


__all__ = ["router"]
