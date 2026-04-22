"""
主应用入口 - FastAPI Application

v0.0.4 版本：
- 基于 NLP（HanLP）自编排内核
- 移除 LLM 依赖
- 结构化记忆处理
- 多维度查询与过滤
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
from .api.nlp_routes import router as nlp_router
from .api.errors import (
    memory_service_exception_handler,
    generic_exception_handler,
)
from .core.exceptions import MemoryServiceError
from .core.config import Config
from .core.logging import setup_logging, get_request_logger


logger = logging.getLogger(__name__)

_worker_manager = None


def validate_config(config: Config) -> None:
    """验证配置"""
    errors = []

    has_databases = any([config.redis, config.postgres, config.qdrant, config.neo4j])
    if not has_databases:
        errors.append("At least one database must be configured")

    if errors:
        error_message = "Configuration validation failed:\n" + "\n".join(f"  - {err}" for err in errors)
        logger.error(error_message)
        raise ValueError(error_message)


def _load_policies_config() -> dict:
    """Load policies configuration from configs/ directory."""
    import json
    import os
    
    candidates = [
        os.path.join(os.path.dirname(__file__), "..", "..", "configs", "policies.json"),
        os.path.join(os.path.dirname(__file__), "..", "..", "configs", "policies.yaml"),
        os.path.join(os.getcwd(), "configs", "policies.json"),
        os.path.join(os.getcwd(), "configs", "policies.yaml"),
    ]
    
    for path in candidates:
        path = os.path.normpath(path)
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    if path.endswith(".json"):
                        return json.load(f)
                    elif path.endswith(".yaml"):
                        import yaml
                        return yaml.safe_load(f)
            except Exception:
                logger.warning("Failed to load policies from %s", path, exc_info=True)
    
    return {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    global _worker_manager

    logger.info("Starting Memory Service v0.0.4 with NLP kernel...")

    config = Config.get_instance()

    try:
        validate_config(config)

        logger.info(f"Environment: {config.env}")
        logger.info(f"Log level: {config.log_level}")

        if config.redis:
            logger.info(f"Redis: {config.redis.host}:{config.redis.port}")
        if config.postgres:
            pg = config.postgres
            logger.info(f"Postgres: {pg.host}:{pg.port}/{pg.database}")
        if config.qdrant:
            logger.info(f"Qdrant: {config.qdrant.host}:{config.qdrant.port}")
        if config.neo4j:
            logger.info(f"Neo4j: {config.neo4j.uri}")

        from .stores import (
            RedisShortTermStore,
            PostgresMidTermLogStore,
            QdrantVectorStore,
            PostgresFactStore,
            Neo4jGraphStore,
        )
        from dataclasses import asdict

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

        # 创建共享 Embedding Adapter（供 PromotionWorker 和写入链路使用）
        shared_embedding_adapter = None
        try:
            import json as _json
            from .adapters.ollama_embedding_adapter import OllamaEmbeddingAdapter

            embedding_config_candidates = [
                os.path.join(os.path.dirname(__file__), "..", "..", "configs", "embedding.json"),
                os.path.join(os.getcwd(), "configs", "embedding.json"),
            ]
            embedding_config_path = None
            for candidate in embedding_config_candidates:
                candidate = os.path.normpath(candidate)
                if os.path.exists(candidate):
                    embedding_config_path = candidate
                    break

            if embedding_config_path:
                with open(embedding_config_path, "r", encoding="utf-8") as f:
                    embedding_cfg = _json.load(f).get("embedding", {})
                ollama_cfg = embedding_cfg.get("available_providers", {}).get("ollama", {})
                shared_embedding_adapter = OllamaEmbeddingAdapter({
                    "base_url": ollama_cfg.get("base_url", "http://localhost:11434"),
                    "model": embedding_cfg.get("model", "qllama/bge-m3:q4_k_m"),
                    "dimension": embedding_cfg.get("dimension", 1024),
                    "timeout_seconds": ollama_cfg.get("timeout_seconds", 120),
                    "cache_enabled": embedding_cfg.get("cache_enabled", True),
                    "cache_max_size": embedding_cfg.get("cache_max_size", 2048),
                    "cache_ttl_seconds": embedding_cfg.get("cache_ttl_seconds", 3600),
                })
                logger.info("✓ Shared embedding adapter initialized")
            else:
                logger.warning("Embedding config not found, PromotionWorker vector promotion disabled")
        except Exception as e:
            logger.warning("Shared embedding adapter init failed: %s", e)

        # 注册后台 Workers
        from .workers.worker_manager import WorkerManager
        from .workers.promotion_worker import PromotionWorker
        from .workers.log_summary_worker import LogSummaryWorker
        from .workers.cleanup_worker import ExpiredDataCleanupWorker

        _worker_manager = WorkerManager()

        policies_config = _load_policies_config()
        policies = policies_config.get("policies", {})

        # Promotion Worker (NLP-based, no LLM required)
        promotion_worker = PromotionWorker(
            stores={
                "mid_term_log_store": stores.get("postgres_log"),
                "qdrant_store": stores.get("qdrant"),
                "postgres_fact_store": stores.get("postgres_fact"),
                "neo4j_store": stores.get("neo4j"),
            },
            embedding_adapter=shared_embedding_adapter,
            config=policies,
        )
        _worker_manager.register(promotion_worker)

        # Log Summary Worker (NLP-based, no LLM required)
        log_summary_worker = LogSummaryWorker(
            postgres_log_store=stores.get("postgres_log"),
            qdrant_store=stores.get("qdrant"),
            embedding_adapter=shared_embedding_adapter,
            config=policies,
        )
        _worker_manager.register(log_summary_worker)

        # Cleanup Worker
        cleanup_worker = ExpiredDataCleanupWorker(
            redis_store=stores.get("redis"),
            postgres_log_store=stores.get("postgres_log"),
            config=policies,
        )
        _worker_manager.register(cleanup_worker)

        await _worker_manager.start_all()
        logger.info("✓ Background workers started")

        logger.info("🚀 v0.0.4 ready to serve requests with NLP kernel!")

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

        try:
            from .stores import close_all_stores
            close_all_stores()
        except (ImportError, AttributeError):
            pass

        logger.info("Shutdown complete")


def create_app(config: Config = None) -> FastAPI:
    """创建 FastAPI 应用"""
    if config is None:
        config = Config.get_instance()

    setup_logging(config.log_level or "INFO")

    app = FastAPI(
        title="Multi-Agent Memory Service",
        description="Universal memory service for AI agents - v0.0.4 with NLP kernel",
        version="0.0.4",
        lifespan=lifespan,
    )

    # CORS 中间件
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
        request_id = request.headers.get("X-Request-ID", f"req_{int(time.time() * 1000)}")

        logger.info(f"Request: {request.method} {request.url.path} (ID: {request_id})")

        try:
            response = await call_next(request)
            duration = (time.time() - start_time) * 1000

            logger.info(
                f"Response: {response.status_code} ({duration:.0f}ms)",
                extra={"request_id": request_id},
            )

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
    app.include_router(nlp_router)

    # 根路径
    @app.get("/")
    async def root():
        return {
            "service": "Multi-Agent Memory Service",
            "version": "0.0.4",
            "status": "running",
            "kernel": "NLP (HanLP)",
            "docs": "/docs",
            "features": [
                "✓ Three-tier memory architecture",
                "✓ NLP-based structured processing",
                "✓ HanLP entity extraction",
                "✓ Multi-dimensional filtering",
                "✓ Semantic chunking",
                "✓ Token-based permissions",
            ],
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
