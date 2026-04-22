"""
配置管理模块

NLP 内核版本 - 移除 LLM 依赖
"""

import os
import json
import re
from pathlib import Path
from typing import Any, Dict, Optional, List
from dataclasses import asdict, dataclass, field, fields
from functools import lru_cache

import yaml


@dataclass
class EmbeddingConfig:
    """Embedding 配置"""
    provider: str = "ollama"
    model: str = "mxbai-embed-large"
    dimension: int = 1024
    batch_size: int = 32
    base_url: Optional[str] = None
    timeout_seconds: float = 120.0
    available_providers: Optional[Dict[str, Any]] = None


@dataclass
class RerankerConfig:
    """Reranker 配置"""
    provider: str = "ollama"
    model: str = "nomic-embed-text"
    top_k: int = 20
    rerank_mode: str = "bi_encoder"
    cross_encoder_max_length: int = 1024
    base_url: Optional[str] = None
    timeout_seconds: float = 120.0
    available_providers: Optional[Dict[str, Any]] = None


@dataclass
class NLPConfig:
    """NLP 引擎配置"""
    device: str = "auto"  # auto | cuda:0 | cuda:1 | cpu
    batch_size: int = 64
    use_gpu_batch: bool = True
    fallback_to_serial: bool = True
    model_name: str = "ELECTRA_SMALL_ZH"
    model_fallback: bool = True
    vram_limit_mb: int = 3500


@dataclass
class ParallelConfig:
    """并行处理配置"""
    max_concurrent_writes: int = 10       # 最大并行写入数
    max_concurrent_recalls: int = 5       # 最大并行召回数（每层）
    max_concurrent_embeddings: int = 16   # 最大并行 embedding 数
    nlp_thread_pool_size: int = 2         # NLP 线程池大小
    embedding_prefetch: bool = True       # 是否在召回时预取 embedding


@dataclass
class RedisConfig:
    """Redis 配置"""
    host: str = "localhost"
    port: int = 6379
    db: int = 0
    password: Optional[str] = None
    ttl_seconds: int = 3600
    pool_size: int = 10


@dataclass
class PostgresConfig:
    """PostgreSQL 配置"""
    host: str = "localhost"
    port: int = 5432
    database: str = "memory_service"
    user: str = "postgres"
    password: str = "postgres"
    pool_size: int = 10


@dataclass
class QdrantConfig:
    """Qdrant 配置"""
    host: str = "localhost"
    port: int = 6333
    collection_name: str = "memory_vectors"
    api_key: Optional[str] = None
    vector_size: int = 1024


@dataclass
class Neo4jConfig:
    """Neo4j 配置"""
    uri: str = "bolt://localhost:7687"
    user: str = "neo4j"
    password: str = "password"
    database: Optional[str] = "neo4j"


@dataclass
class MemoryValueWeightsConfig:
    """记忆价值权重配置"""
    importance: float = 0.3
    relevance: float = 0.3
    timeliness: float = 0.2
    uniqueness: float = 0.2


@dataclass
class PolicyConfig:
    """策略配置"""
    auto_promote_to_knowledge: bool = True
    min_importance_for_log: float = 0.65
    min_confidence_for_fact_upsert: float = 0.80
    redact_sensitive_data: bool = True
    memory_value_weights: Optional[MemoryValueWeightsConfig] = None
    memory_value_threshold: float = 0.5


@dataclass
class OrchestrationConfig:
    """编排配置（NLP 内核版本）"""
    promotion_candidate_query_limit: int = 80
    rerank_top_k_cap: int = 50
    rerank_fallback_top_k: int = 20
    recall_log_first_mid_term_top_k: int = 10
    recall_policy_max_top_k: int = 100
    recall_policy_default_time_window_hours: int = 24
    graph_relations_per_entity_limit: int = 10
    graph_entity_neighbor_cap: int = 5
    graph_blocks_return_floor: int = 20
    graph_blocks_return_top_k_multiplier: int = 2
    response_preview_block_count: int = 5
    recall_rerank_enabled: bool = True
    recall_rerank_min_blocks: int = 3
    recall_fail_fast: bool = False
    request_timeout_seconds: float = 120.0


@dataclass
class AuthConfig:
    """认证配置"""
    token_provider: str = "internal"
    default_scope_map: Dict[str, List[str]] = field(default_factory=dict)
    jwt_secret: str = "change_this_before_production"
    access_token_minutes: int = 60
    refresh_token_minutes: int = 10080
    auth_store_path: Optional[str] = None
    bootstrap_admin_username: str = "admin"
    bootstrap_admin_password: str = "admin123456"
    bootstrap_admin_email: str = "admin@local.memory"
    max_failed_attempts: int = 5
    lockout_duration_minutes: int = 15


@dataclass
class ServiceConfig:
    """服务总配置（NLP 内核版本）"""
    env: str = "development"
    log_level: str = "INFO"
    default_response_mode: str = "agent_friendly"

    auth: Optional[AuthConfig] = None
    embedding: Optional[EmbeddingConfig] = None
    reranker: Optional[RerankerConfig] = None
    nlp: Optional[NLPConfig] = field(default_factory=NLPConfig)
    parallel: Optional[ParallelConfig] = field(default_factory=ParallelConfig)
    redis: Optional[RedisConfig] = None
    postgres: Optional[PostgresConfig] = None
    qdrant: Optional[QdrantConfig] = None
    neo4j: Optional[Neo4jConfig] = None
    policies: Optional[PolicyConfig] = None
    orchestration: Optional[OrchestrationConfig] = None

    def _apply_defaults(self) -> "ServiceConfig":
        """应用默认值"""
        if self.auth is None:
            self.auth = AuthConfig()
        if self.auth.jwt_secret == "change_this_before_production":
            self.auth.jwt_secret = os.getenv(
                "AUTH_JWT_SECRET", "dev-insecure-memory-service-secret"
            )
        if not self.auth.auth_store_path:
            self.auth.auth_store_path = str(
                Path(__file__).parent.parent.parent.parent / "configs" / "auth_store.json"
            )

        if self.nlp is None:
            self.nlp = NLPConfig()

        if self.policies is None:
            self.policies = PolicyConfig()
        else:
            if self.policies.memory_value_weights is None:
                self.policies.memory_value_weights = MemoryValueWeightsConfig()

        if self.embedding is not None:
            if self.embedding.dimension is None:
                self.embedding.dimension = 1024 if self.embedding.provider == "ollama" else 1536
            if self.embedding.base_url is None and self.embedding.provider == "ollama":
                self.embedding.base_url = "http://127.0.0.1:11434"

        if self.reranker is not None:
            if self.reranker.base_url is None and self.reranker.provider == "ollama":
                self.reranker.base_url = "http://127.0.0.1:11434"

        if self.redis is not None:
            if self.redis.ttl_seconds is None:
                self.redis.ttl_seconds = 3600

        if self.postgres is not None:
            if self.postgres.pool_size is None:
                self.postgres.pool_size = 10

        if self.qdrant is not None:
            if self.qdrant.vector_size is None and self.embedding:
                self.qdrant.vector_size = self.embedding.dimension
            elif self.qdrant.vector_size is None:
                self.qdrant.vector_size = 1024

        if self.orchestration is None:
            self.orchestration = OrchestrationConfig()

        return self

    def orchestration_dict(self) -> Dict[str, Any]:
        """Orchestration settings as a dict"""
        return asdict(self.orchestration) if self.orchestration else {}

    def to_adapter_dict(self) -> Dict[str, Any]:
        """Sections needed by AdapterFactory.create_all_adapters"""
        out: Dict[str, Any] = {}
        if self.embedding:
            out["embedding"] = asdict(self.embedding)
        if self.reranker:
            out["reranker"] = asdict(self.reranker)
        return out

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ServiceConfig":
        """从字典创建配置"""
        auth_data = data.get("auth", {})
        embedding_data = data.get("embedding")
        reranker_data = data.get("reranker")
        nlp_data = data.get("nlp")
        redis_data = data.get("stores", {}).get("short_term", {})
        pg_data = data.get("stores", {}).get("mid_term", {})
        qdrant_data = data.get("stores", {}).get("long_term_vector", {})
        neo4j_data = data.get("stores", {}).get("long_term_graph", {})
        policies_data = data.get("policies", {})
        orchestration_data = data.get("orchestration", {}) or {}

        memory_value_weights_data = policies_data.get("memory_value_weights", {})
        memory_value_weights = None
        if memory_value_weights_data:
            memory_value_weights = MemoryValueWeightsConfig(
                importance=memory_value_weights_data.get("importance", 0.3),
                relevance=memory_value_weights_data.get("relevance", 0.3),
                timeliness=memory_value_weights_data.get("timeliness", 0.2),
                uniqueness=memory_value_weights_data.get("uniqueness", 0.2),
            )

        auth_kwargs = _filter_dataclass_kwargs(AuthConfig, auth_data)
        embedding_kwargs = _filter_dataclass_kwargs(EmbeddingConfig, embedding_data)
        reranker_kwargs = _filter_dataclass_kwargs(RerankerConfig, reranker_data)
        nlp_kwargs = _filter_dataclass_kwargs(NLPConfig, nlp_data)
        redis_kwargs = _filter_dataclass_kwargs(RedisConfig, redis_data)
        pg_kwargs = _filter_dataclass_kwargs(PostgresConfig, pg_data)
        qdrant_kwargs = _filter_dataclass_kwargs(QdrantConfig, qdrant_data)
        neo4j_kwargs = _filter_dataclass_kwargs(Neo4jConfig, neo4j_data)
        orchestration_kwargs = _filter_dataclass_kwargs(OrchestrationConfig, orchestration_data)

        return cls(
            env=data.get("env", "development"),
            log_level=data.get("log_level", "INFO"),
            default_response_mode=data.get("default_response_mode", "agent_friendly"),
            auth=AuthConfig(**auth_kwargs) if auth_kwargs else None,
            embedding=EmbeddingConfig(**embedding_kwargs) if embedding_kwargs else None,
            reranker=RerankerConfig(**reranker_kwargs) if reranker_kwargs else None,
            nlp=NLPConfig(**nlp_kwargs) if nlp_kwargs else None,
            redis=RedisConfig(**redis_kwargs) if redis_kwargs else None,
            postgres=PostgresConfig(**pg_kwargs) if pg_kwargs else None,
            qdrant=QdrantConfig(**qdrant_kwargs) if qdrant_kwargs else None,
            neo4j=Neo4jConfig(**neo4j_kwargs) if neo4j_kwargs else None,
            policies=PolicyConfig(
                auto_promote_to_knowledge=policies_data.get("auto_promote_to_knowledge", True),
                min_importance_for_log=policies_data.get("min_importance_for_log", 0.65),
                min_confidence_for_fact_upsert=policies_data.get("min_confidence_for_fact_upsert", 0.80),
                redact_sensitive_data=policies_data.get("redact_sensitive_data", True),
                memory_value_weights=memory_value_weights,
                memory_value_threshold=policies_data.get("memory_value_threshold", 0.5),
            ) if policies_data else None,
            orchestration=OrchestrationConfig(**orchestration_kwargs) if orchestration_kwargs else None,
        )


def _substitute_env_vars(value: Any) -> Any:
    """环境变量替换"""
    if isinstance(value, str):
        def replace_env_var(match):
            env_var = match.group(1)
            default_value = match.group(2) if match.group(2) is not None else ""
            return os.getenv(env_var, default_value)

        pattern = r'\$\{([^}:]+)(?::([^}]*))?\}'
        return re.sub(pattern, replace_env_var, value)
    elif isinstance(value, dict):
        return {k: _substitute_env_vars(v) for k, v in value.items()}
    elif isinstance(value, list):
        return [_substitute_env_vars(item) for item in value]
    return value


def _merge_dicts(*dicts: Dict[str, Any]) -> Dict[str, Any]:
    """合并多个字典，后者覆盖前者"""
    result = {}
    for d in dicts:
        for key, value in d.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = _merge_dicts(result[key], value)
            else:
                result[key] = value
    return result


def _filter_dataclass_kwargs(cls_type: Any, data: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """仅保留 dataclass 声明字段"""
    if not isinstance(data, dict):
        return {}
    allowed = {f.name for f in fields(cls_type)}
    return {k: v for k, v in data.items() if k in allowed}


def _load_env_file(env_file: Path) -> Dict[str, str]:
    """加载.env 文件"""
    env_vars = {}
    if env_file.exists():
        with open(env_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    env_vars[key.strip()] = value.strip()
    return env_vars


def _load_config_files(config_dir: Optional[str] = None) -> Dict[str, Any]:
    """加载配置文件"""
    config_files = [
        "defaults.json",
        "service.json",
        "auth.json",
        "embedding.json",
        "reranker.json",
        "databases.json",
        "policies.json",
    ]

    if config_dir and Path(config_dir).is_dir():
        merged_config = {}

        env_file = Path(config_dir) / ".env"
        env_vars = _load_env_file(env_file)
        if env_vars:
            os.environ.update(env_vars)

        for config_file in config_files:
            file_path = Path(config_dir) / config_file
            if file_path.exists():
                with open(file_path, "r", encoding="utf-8") as f:
                    file_config = json.load(f)
                    if file_config:
                        merged_config = _merge_dicts(merged_config, file_config)
        return merged_config

    return {}


@lru_cache(maxsize=1)
def get_config(config_path: Optional[str] = None) -> ServiceConfig:
    """获取配置单例"""
    if config_path:
        path_obj = Path(config_path)
        if path_obj.is_dir():
            data = _load_config_files(config_path)
        elif path_obj.is_file():
            with open(path_obj, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
        else:
            data = {}
    else:
        configs_dir = Path(__file__).parent.parent.parent.parent / "configs"
        if configs_dir.is_dir():
            data = _load_config_files(str(configs_dir))
        else:
            data = {}

    data = _substitute_env_vars(data)
    config = ServiceConfig.from_dict(data)
    return config._apply_defaults()


load_config = get_config


class Config:
    """Thin wrapper so legacy code can call Config.get_instance()."""

    @classmethod
    def get_instance(cls, config_path: Optional[str] = None) -> ServiceConfig:
        return get_config(config_path)
