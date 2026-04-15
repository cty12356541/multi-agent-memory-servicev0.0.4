"""
改进的编排器 - Orchestrator v2

优化：
1. 支持极速通道
2. 智能路由
3. 并发控制
4. 更好的降级处理
5. 详细的追踪
"""

import asyncio
import logging
import time
from typing import List, Dict, Any, Optional

from ..core.exceptions import MemoryServiceError, TimeoutError
from ..core.constants import TokenPermission, RecallLayer, DegradationType
from ..core.concurrency import ConcurrentLimiter, TimeoutManager
from ..domain.entities.memory import MemoryBlock, WriteResult
from ..domain.entities.plans import ExecutionPlan
from ..domain.entities.trace import TraceInfo
from ..domain.entities.request_context import RequestContext
from ..domain.events.memory_events import MemoryWrittenEvent
from .router_service import RouterService
from .fast_recall_service import FastRecallService
from .request_interpreter_v2 import RequestInterpreterV2


logger = logging.getLogger(__name__)


class OrchestratorV2:
    """
    改进的编排器
    
    核心改进：
    1. 极速通道优先
    2. 智能路由决策
    3. 并发控制（LLM、数据库）
    4. 超时保护
    5. 详细追踪
    6. 使用 StoreManager 统一管理连接
    """
    
    def __init__(
        self,
        auth_service: Any,
        recall_service: Any,
        formatter_service: Any,
        rerank_service: Any,
        promotion_service: Any,
        llm_adapter: Any,
        embedding_adapter: Any,
        config: Any,
        event_bus: Optional[Any] = None,
        # 新增：可选的预注入 store 实例
        redis_store: Optional[Any] = None,
        qdrant_store: Optional[Any] = None,
        postgres_store: Optional[Any] = None,
    ):
        self.auth = auth_service
        self.recall = recall_service
        self.formatter = formatter_service
        self.rerank = rerank_service
        self.promotion = promotion_service
        self.llm = llm_adapter
        self.embedding = embedding_adapter
        self.config = config
        self.event_bus = event_bus
        
        # 使用预注入的 store 或从 StoreManager 获取
        from ..stores.manager import get_store_manager
        self._store_manager = get_store_manager()
        
        self._redis_store = redis_store  # 优先使用预注入
        self._qdrant_store = qdrant_store
        self._postgres_store = postgres_store
        
        # 极速通道（使用统一管理的 store）
        self.fast_recall = FastRecallService(
            redis_store=self._get_redis_store(),
            qdrant_store=self._get_qdrant_store(),
            reranker_adapter=rerank_service,
            embedding_adapter=embedding_adapter,
            config=config,
        )
        
        # 智能路由
        self.router = RouterService(
            fast_recall_service=self.fast_recall,
            config=config,
        )
        
        # 解释器
        self.interpreter = RequestInterpreterV2(llm_adapter, config)
        
        # 并发控制
        self.limiter = ConcurrentLimiter()
        self.limiter.register_semaphore("llm", config.llm.max_concurrent)
        self.limiter.register_semaphore("db", config.orchestration.max_concurrent_db_queries)
        self.limiter.register_semaphore("requests", config.orchestration.max_concurrent_requests)
    
    async def process_request(
        self,
        ctx: RequestContext,
        request: str,
        top_k: int = 20,
        **kwargs,
    ) -> Dict[str, Any]:
        """
        处理请求
        
        Args:
            ctx: 请求上下文
            request: 请求文本
            top_k: 返回数量
            **kwargs: 其他参数
        
        Returns:
            Dict: 响应结果
        """
        trace = TraceInfo(
            request_id=ctx.request_id,
            agent_name=ctx.agent_name,
            llm_route="unknown",
        )
        
        start_time = time.time()
        
        try:
            # 1. 权限验证
            self._validate_permissions(ctx, "memory:read")
            
            # 2. 智能路由（极速通道 vs 标准通道）
            path_type, fast_results = await self.router.route_request(request, ctx, top_k)
            
            if path_type == "fast" and fast_results:
                # 极速通道成功
                trace.llm_route = "fast_path"
                trace.sources_returned = len(fast_results)
                trace.add_timing("recall", int((time.time() - start_time) * 1000))
                
                answer = await self.formatter.format_for_agent(
                    fast_results,
                    ctx,
                    ctx.response_mode,
                )
                
                return {
                    "request_id": trace.request_id,
                    "agent_name": ctx.agent_name,
                    "permission": ctx.token_permission.value,
                    "answer": answer,
                    "memory_blocks": [b.to_dict() for b in fast_results],
                    "writes": [],
                    "trace": trace.to_dict(),
                    "execution_details": {
                        "path": "fast",
                        "duration_ms": int((time.time() - start_time) * 1000),
                    },
                }
            
            # 3. 标准通道
            trace.llm_route = "standard_path"
            
            # 生成执行计划
            interpret_start = time.time()
            async with self.limiter.context("llm"):
                plan = await self.interpreter.interpret(request, ctx)
            
            trace.add_timing("interpret", int((time.time() - interpret_start) * 1000))
            
            # 验证权限（写入）
            if plan.write_steps:
                self._validate_permissions(ctx, "memory:write")
            
            # 召回
            recall_start = time.time()
            async with TimeoutManager(self.config.orchestration.request_timeout_seconds, "recall"):
                memory_blocks = await self.recall.recall(
                    ctx, plan.recall_steps, request, trace
                )
            
            trace.add_timing("recall", int((time.time() - recall_start) * 1000))
            trace.sources_returned = len(memory_blocks)
            
            # 重排序
            if memory_blocks and self.config.orchestration.recall_rerank_enabled:
                rerank_start = time.time()
                memory_blocks = await self._rerank_with_concurrency(
                    request, memory_blocks, ctx, top_k
                )
                trace.add_timing("rerank", int((time.time() - rerank_start) * 1000))
            
            # 格式化
            format_start = time.time()
            answer = await self.formatter.format_for_agent(
                memory_blocks, ctx, ctx.response_mode
            )
            trace.add_timing("format", int((time.time() - format_start) * 1000))
            
            # 写入
            write_results = []
            if plan.write_steps and ctx.can_write and ctx.write_back and not ctx.dry_run:
                write_results = await self._execute_writes(ctx, plan, trace)
            
            # 提升任务（异步，不阻塞）
            if plan.has_promotes() and ctx.can_write and ctx.write_back and not ctx.dry_run:
                asyncio.create_task(self._execute_promotes_async(ctx, plan, trace))
            
            trace.mark_completed()
            
            duration_ms = int((time.time() - start_time) * 1000)
            
            return {
                "request_id": trace.request_id,
                "agent_name": ctx.agent_name,
                "permission": ctx.token_permission.value,
                "answer": answer,
                "memory_blocks": [b.to_dict() for b in memory_blocks],
                "writes": [w.to_dict() for w in write_results],
                "trace": trace.to_dict(),
                "execution_details": {
                    "path": "standard",
                    "duration_ms": duration_ms,
                },
            }
            
        except Exception as e:
            logger.exception(f"Request {ctx.request_id} failed: {e}")
            trace.error_message = str(e)
            trace.error_type = type(e).__name__
            trace.mark_completed()
            
            raise MemoryServiceError(
                f"Request processing failed: {str(e)}",
                details={
                    "request_id": ctx.request_id,
                    "trace": trace.to_dict(),
                },
            ) from e
    
    async def _rerank_with_concurrency(
        self,
        query: str,
        blocks: List[MemoryBlock],
        ctx: RequestContext,
        top_k: int,
    ) -> List[MemoryBlock]:
        """并发安全重排序"""
        try:
            return await self.rerank.rerank(query, blocks, ctx, top_k)
        except Exception as e:
            logger.warning(f"Rerank failed, returning original order: {e}")
            return blocks
    
    async def _execute_writes(
        self,
        ctx: RequestContext,
        plan: ExecutionPlan,
        trace: TraceInfo,
    ) -> List[WriteResult]:
        """执行写入操作"""
        write_results = []
        
        for step in plan.write_steps:
            try:
                result = await self._write_to_layer(ctx, step)
                write_results.append(result)
                trace.add_write_action(
                    target=step.target_layer.value,
                    status=result.status,
                    summary=result.summary,
                )
            except Exception as e:
                logger.error(f"Write to {step.target_layer.value} failed: {e}")
                write_results.append(WriteResult(
                    target=step.target_layer.value,
                    status="failed",
                    summary=f"写入失败: {str(e)}",
                    count=0,
                ))
        
        return write_results
    
    async def _write_to_layer(self, ctx: RequestContext, step) -> WriteResult:
        """写入到指定层"""
        from ..domain.entities.memory import MemorySource
        
        if step.target_layer == RecallLayer.MID_TERM:
            from ..stores.mid_term.postgres_log_store import PostgresMidTermLogStore
            from ..core.config import get_config
            
            config = get_config()
            store = PostgresMidTermLogStore(config.postgres.__dict__)
            
            event = {
                "event_type": "goal_received",
                "content": step.content,
                "importance_score": step.importance_score,
                "visibility_scope": step.scope.value,
                "structured_payload": {},
                "source": MemorySource.USER_INPUT.value,
                "metadata": {
                    "tenant_id": ctx.tenant_id,
                    "workspace_id": ctx.workspace_id,
                    "agent_name": ctx.agent_name,
                },
            }
            
            success = await store.append(event)
            
            return WriteResult(
                target=step.target_layer.value,
                status="written" if success else "failed",
                summary="已写入中期日志" if success else "写入失败",
                count=1 if success else 0,
            )
        
        # 其他层的写入逻辑...
        
        return WriteResult(
            target=step.target_layer.value,
            status="skipped",
            summary=f"暂不支持 {step.target_layer.value} 写入",
            count=0,
        )
    
    async def _execute_promotes_async(
        self,
        ctx: RequestContext,
        plan: ExecutionPlan,
        trace: TraceInfo,
    ) -> None:
        """异步执行提升任务"""
        try:
            from ..stores.mid_term.postgres_log_store import PostgresMidTermLogStore
            from ..core.config import get_config
            
            config = get_config()
            store = PostgresMidTermLogStore(config.postgres.__dict__)
            
            for step in plan.promote_steps:
                candidates = await store.query(
                    filters={
                        "workspace_id": ctx.workspace_id,
                        "agent_name": ctx.agent_name,
                        "promotion_status": "not_promoted",
                    },
                    limit=config.orchestration.promotion_candidate_query_limit,
                )
                
                if candidates:
                    stats = await self.promotion.promote_logs_to_knowledge(
                        candidates,
                        min_importance=step.min_importance,
                        min_confidence=step.min_confidence,
                        target_layers=step.target_layers,
                    )
                    
                    logger.info(f"Promotion completed: {stats}")
        
        except Exception as e:
            logger.error(f"Promotion task failed: {e}")
    
    def _validate_permissions(self, ctx: RequestContext, permission: str) -> None:
        """验证权限"""
        from ..core.permissions import get_permission_checker
        
        checker = get_permission_checker()
        checker.require_permission(ctx, permission)
    
    def _get_redis_store(self) -> Any:
        """获取 Redis 存储（优先预注入，否则使用 StoreManager）"""
        if self._redis_store is not None:
            return self._redis_store
        return self._store_manager.redis
    
    def _get_qdrant_store(self) -> Any:
        """获取 Qdrant 存储（优先预注入，否则使用 StoreManager）"""
        if self._qdrant_store is not None:
            return self._qdrant_store
        return self._store_manager.qdrant
    
    def _get_postgres_store(self) -> Any:
        """获取 PostgreSQL 存储（优先预注入，否则使用 StoreManager）"""
        if self._postgres_store is not None:
            return self._postgres_store
        return self._store_manager.postgres_mid_term
