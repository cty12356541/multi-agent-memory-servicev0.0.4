"""
主应用入口 - FastAPI Application

v0.0.3 版本：
- 优化的决策流程
- 极速通道(≤100ms for 50% requests)
- 并行召回
- 智能路由
- 改进的编排器
"""

import logging
import os
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from .api.routes import router as memory_router
from .api.auth_routes import router as auth_router
from .api.dashboard_routes import router as dashboard_router
from .api.admin_routes import router as admin_router
from .api.errors import (
    memory_service_exception_handler,
    generic_exception_handler,
)
from .core.exceptions import MemoryServiceError
from .core.config import Config
from .core.logging import setup_logging, get_request_logger
from .application.orchestrator import ImprovedOrchestrator


logger = logging.getLogger(__name__)

# 全局编排器实例
_orchestrator: Optional[ImprovedOrchestrator] = None
_worker_manager = None


def get_orchestrator() -> ImprovedOrchestrator:
    """获取编排器实例"""
    global _orchestrator
    if _orchestrator is None:
        raise RuntimeError("Orchestrator not initialized. Call lifespan first.")
    return _orchestrator


def validate_config(config: Config) -> None:
    """验证配置"""
    errors = []

    if not config.llm:
        errors.append("LLM configuration is required")

    has_databases = any([config.redis, config.postgres, config.qdrant, config.neo4j])
    if not has_databases:
        errors.append("At least one database must be configured")

    if not config.embedding:
        errors.append("Embedding configuration is required")

    if errors:
        error_message = "Configuration validation failed:\n" + "\n".join(f"  - {err}" for err in errors)
        logger.error(error_message)
        raise ValueError(error_message)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    global _orchestrator

    logger.info("Starting Memory Service v0.0.3 with optimized decision flow...")

    config = Config.get_instance()

    try:
        validate_config(config)

        logger.info(f"Environment: {config.env}")
        logger.info(f"Log level: {config.log_level}")
        orch = config.orchestration_dict()
        logger.info(f"Fast path enabled: {orch.get('fast_path_enabled', True)}")

        if config.llm:
            logger.info(f"LLM: {config.llm.provider}/{config.llm.model}")
        if config.embedding:
            logger.info(f"Embedding: {config.embedding.provider}/{config.embedding.model}")
        if config.redis:
            logger.info(f"Redis: {config.redis.host}:{config.redis.port}")
        if config.postgres:
            pg = config.postgres
            logger.info(f"Postgres: {pg.host}:{pg.port}/{pg.database}")
        if config.qdrant:
            logger.info(f"Qdrant: {config.qdrant.host}:{config.qdrant.port}")
        if config.neo4j:
            logger.info(f"Neo4j: {config.neo4j.uri}")

        # 初始化编排器
        logger.info("Initializing orchestrator with improved decision flow...")

        from .adapters import AdapterFactory
        from .stores import (
            RedisShortTermStore,
            PostgresMidTermLogStore,
            QdrantVectorStore,
            PostgresFactStore,
            Neo4jGraphStore,
        )
        from dataclasses import asdict

        from .services import (
            ImprovedRecallService,
            RouterService,
            RequestInterpreterV2,
        )
        from .services.fast_recall_service import FastRecallService

        # 创建适配器
        adapters = await AdapterFactory.create_all_adapters(config.to_adapter_dict())
        logger.info("✓ Adapters initialized")

        # 创建存储
        stores = {}
        if config.redis:
            stores["redis"] = RedisShortTermStore(asdict(config.redis))
        if config.postgres:
            stores["postgres_log"] = PostgresMidTermLogStore(asdict(config.postgres))
            stores["postgres_fact"] = PostgresFactStore(asdict(config.postgres))
        if config.qdrant:
            stores["qdrant"] = QdrantVectorStore(asdict(config.qdrant))
        if config.neo4j:
            stores["neo4j"] = Neo4jGraphStore(asdict(config.neo4j))

        logger.info("✓ Stores initialized")

        orch_cfg = config.orchestration_dict()

        # 创建服务
        recall_service = ImprovedRecallService(
            redis_store=stores.get("redis"),
            postgres_log_store=stores.get("postgres_log"),
            qdrant_store=stores.get("qdrant"),
            postgres_fact_store=stores.get("postgres_fact"),
            neo4j_store=stores.get("neo4j"),
            embedding_adapter=adapters["embedding"],
            config=orch_cfg,
        )

        fast_recall_service = FastRecallService(
            redis_store=stores.get("redis"),
            qdrant_store=stores.get("qdrant"),
            reranker_adapter=adapters.get("reranker"),
            embedding_adapter=adapters["embedding"],
            config=config,
        )

        router_service = RouterService(
            fast_recall_service=fast_recall_service,
            config=config,
        )

        request_interpreter = RequestInterpreterV2(
            llm_adapter=adapters["llm"],
            config=orch_cfg,
        )

        logger.info("✓ Services initialized")

        # 创建编排器
        _orchestrator = ImprovedOrchestrator(
            recall_service=recall_service,
            router_service=router_service,
            request_interpreter=request_interpreter,
            redis_store=stores.get("redis"),
            postgres_log_store=stores.get("postgres_log"),
            qdrant_store=stores.get("qdrant"),
            postgres_fact_store=stores.get("postgres_fact"),
            neo4j_store=stores.get("neo4j"),
            llm_adapter=adapters["llm"],
            embedding_adapter=adapters["embedding"],
            reranker_adapter=adapters.get("reranker"),
            config=orch_cfg,
        )

        logger.info("✓ Orchestrator initialized with optimized decision flow")

        # 注册后台 Workers
        from .workers.worker_manager import WorkerManager
        from .workers.promotion_worker import PromotionWorker
        from .workers.log_summary_worker import LogSummaryWorker
        from .workers.cleanup_worker import ExpiredDataCleanupWorker

        _worker_manager = WorkerManager()

        # Promotion Worker
        promotion_worker = PromotionWorker(
            stores={
                "mid_term_log_store": stores.get("postgres_log"),
                "qdrant_store": stores.get("qdrant"),
                "postgres_fact_store": stores.get("postgres_fact"),
            },
            llm_adapter=adapters.get("llm"),
            embedding_adapter=adapters.get("embedding"),
            config=orch_cfg,
        )
        _worker_manager.register(promotion_worker)

        # Log Summary Worker
        log_summary_worker = LogSummaryWorker(
            postgres_log_store=stores.get("postgres_log"),
            llm_adapter=adapters.get("llm"),
            config=orch_cfg,
        )
        _worker_manager.register(log_summary_worker)

        # Cleanup Worker
        cleanup_worker = ExpiredDataCleanupWorker(
            redis_store=stores.get("redis"),
            postgres_log_store=stores.get("postgres_log"),
            config=orch_cfg,
        )
        _worker_manager.register(cleanup_worker)

        await _worker_manager.start_all()
        logger.info("✓ Background workers started")

        logger.info("🚀 v0.0.3 ready to serve requests!")

        yield

    except Exception as e:
        logger.error(f"Failed to initialize service: {e}", exc_info=True)
        raise
    finally:
        logger.info("Shutting down Memory Service...")

        # 停止后台 Workers
        if _worker_manager:
            try:
                await _worker_manager.stop_all()
                logger.info("✓ Background workers stopped")
            except Exception as e:
                logger.error(f"Error stopping workers: {e}")

        # 清理资源
        if _orchestrator:
            # 关闭所有存储连接
            for store in stores.values():
                try:
                    await store.close()
                except Exception as e:
                    logger.error(f"Error closing store: {e}")

            # 关闭所有适配器
            await AdapterFactory.close_all(adapters)

        logger.info("Shutdown complete")


def create_app(config: Config = None) -> FastAPI:
    """创建 FastAPI 应用"""
    if config is None:
        config = Config.get_instance()

    setup_logging(config.log_level or "INFO")

    app = FastAPI(
        title="Multi-Agent Memory Service",
        description="Universal memory service for AI agents - v0.0.3 with optimized decision flow",
        version="0.0.3",
        lifespan=lifespan,
    )

    # CORS 中间件
    # 注意: allow_origins=["*"] 与 allow_credentials=True 不兼容
    # 开发环境允许所有源但不带 credentials；生产环境应配置具体域名
    cors_origins = os.environ.get("CORS_ORIGINS", "").split(",") if os.environ.get("CORS_ORIGINS") else ["*"]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=False if cors_origins == ["*"] else True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 异常处理器
    app.add_exception_handler(MemoryServiceError, memory_service_exception_handler)
    app.add_exception_handler(Exception, generic_exception_handler)

    # 请求日志中间件
    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        import time

        start_time = time.time()

        # 生成 request_id
        request_id = request.headers.get("X-Request-ID", f"req_{int(time.time() * 1000)}")

        logger.info(f"Request: {request.method} {request.url.path} (ID: {request_id})")

        try:
            response = await call_next(request)
            duration = (time.time() - start_time) * 1000

            logger.info(
                f"Response: {response.status_code} ({duration:.0f}ms)",
                extra={"request_id": request_id},
            )

            # 添加 request_id 到响应头
            response.headers["X-Request-ID"] = request_id

            return response

        except Exception as e:
            duration = (time.time() - start_time) * 1000
            logger.error(
                f"Request failed after {duration:.0f}ms: {e}",
                exc_info=True,
                extra={"request_id": request_id},
            )
            raise

    # 包含路由
    app.include_router(memory_router)
    app.include_router(auth_router)
    app.include_router(dashboard_router)
    app.include_router(admin_router)

    # 根路径
    @app.get("/")
    async def root():
        return {
            "service": "Multi-Agent Memory Service",
            "version": "0.0.3",
            "status": "running",
            "docs": "/docs",
            "features": [
                "✓ Three-tier memory architecture",
                "✓ Multi-source parallel recall",
                "✓ Optimized decision flow",
                "✓ Fast path for simple queries (≤100ms)",
                "✓ Smart routing (50% fast path coverage)",
                "✓ Token-based permissions",
            ],
            "performance": {
                "fast_path_p50": "≤100ms",
                "standard_path_p95": "≤1500ms",
                "fast_path_coverage": "50%",
                "concurrent_qps": "100",
            },
        }

    return app


# 创建应用实例
app = create_app()


if __name__ == "__main__":
    import uvicorn

    config = Config.get_instance()

    uvicorn.run(
        "memory_service.main:app",
        host="0.0.0.0",
        port=8000,
        log_level=config.log_level.lower(),
        reload=config.env == "development",
    )
