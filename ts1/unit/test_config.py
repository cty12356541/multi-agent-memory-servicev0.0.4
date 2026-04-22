"""Unit tests for memory_service.core.config module."""

import os
from dataclasses import fields as dataclass_fields

import pytest

from memory_service.core.config import (
    AuthConfig,
    Config,
    EmbeddingConfig,
    MemoryValueWeightsConfig,
    OrchestrationConfig,
    PolicyConfig,
    PostgresConfig,
    QdrantConfig,
    RedisConfig,
    RerankerConfig,
    ServiceConfig,
    _filter_dataclass_kwargs,
    _merge_dicts,
    _substitute_env_vars,
    Neo4jConfig,
)


# ---------------------------------------------------------------------------
# ServiceConfig defaults & construction
# ---------------------------------------------------------------------------

class TestServiceConfigDefaults:
    """Default values on freshly constructed ServiceConfig."""

    def test_default_env_is_development(self):
        cfg = ServiceConfig()
        assert cfg.env == "development"

    def test_default_log_level_is_info(self):
        cfg = ServiceConfig()
        assert cfg.log_level == "INFO"

    def test_default_response_mode(self):
        cfg = ServiceConfig()
        assert cfg.default_response_mode == "agent_friendly"

    def test_optional_sections_default_to_none(self):
        cfg = ServiceConfig()
        assert cfg.auth is None
        assert cfg.redis is None
        assert cfg.postgres is None
        assert cfg.qdrant is None
        assert cfg.neo4j is None


class TestServiceConfigApplyDefaults:
    """_apply_defaults fills in missing sub-configs."""

    def test_creates_auth_when_none(self):
        cfg = ServiceConfig()._apply_defaults()
        assert isinstance(cfg.auth, AuthConfig)

    def test_creates_policies_when_none(self):
        cfg = ServiceConfig()._apply_defaults()
        assert isinstance(cfg.policies, PolicyConfig)

    def test_policies_memory_value_weights_filled_when_policies_provided(self):
        """When policies is provided but weights are None, _apply_defaults fills them."""
        cfg = ServiceConfig(policies=PolicyConfig())._apply_defaults()
        assert isinstance(cfg.policies.memory_value_weights, MemoryValueWeightsConfig)

    def test_policies_memory_value_weights_none_on_fresh_default(self):
        """When policies is None, _apply_defaults creates PolicyConfig() with weights=None."""
        cfg = ServiceConfig()._apply_defaults()
        assert cfg.policies.memory_value_weights is None

    def test_orchestration_filled(self):
        cfg = ServiceConfig()._apply_defaults()
        assert isinstance(cfg.orchestration, OrchestrationConfig)

    def test_embedding_ollama_gets_default_base_url(self):
        cfg = ServiceConfig(embedding=EmbeddingConfig(provider="ollama"))._apply_defaults()
        assert cfg.embedding.base_url == "http://127.0.0.1:11434"

    def test_returns_self(self):
        cfg = ServiceConfig()
        result = cfg._apply_defaults()
        assert result is cfg


# ---------------------------------------------------------------------------
# from_dict
# ---------------------------------------------------------------------------

class TestServiceConfigFromDict:
    """ServiceConfig.from_dict builds config from a flat/nested dict."""

    def test_minimal_dict_gives_defaults(self):
        cfg = ServiceConfig.from_dict({})
        assert cfg.env == "development"

    def test_overrides_env(self):
        cfg = ServiceConfig.from_dict({"env": "production"})
        assert cfg.env == "production"

    def test_overrides_log_level(self):
        cfg = ServiceConfig.from_dict({"log_level": "DEBUG"})
        assert cfg.log_level == "DEBUG"

    def test_nested_auth(self):
        cfg = ServiceConfig.from_dict({"auth": {"jwt_secret": "my-secret"}})
        assert cfg.auth is not None
        assert cfg.auth.jwt_secret == "my-secret"

    def test_nested_stores_redis(self):
        cfg = ServiceConfig.from_dict({"stores": {"short_term": {"host": "redis-host", "port": 9999}}})
        assert cfg.redis is not None
        assert cfg.redis.host == "redis-host"
        assert cfg.redis.port == 9999

    def test_nested_stores_postgres(self):
        cfg = ServiceConfig.from_dict({"stores": {"mid_term": {"host": "pg-host"}}})
        assert cfg.postgres is not None
        assert cfg.postgres.host == "pg-host"


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

class TestSubstituteEnvVars:
    """_substitute_env_vars replaces ${VAR} and ${VAR:default} patterns."""

    def test_plain_string_unchanged(self):
        assert _substitute_env_vars("hello") == "hello"

    def test_env_var_substitution(self, monkeypatch):
        monkeypatch.setenv("MY_TEST_VAR", "42")
        assert _substitute_env_vars("${MY_TEST_VAR}") == "42"

    def test_env_var_with_default_when_missing(self):
        result = _substitute_env_vars("${NONEXISTENT_VAR:fallback}")
        assert result == "fallback"

    def test_nested_dict_substitution(self, monkeypatch):
        monkeypatch.setenv("TEST_HOST", "myhost")
        result = _substitute_env_vars({"key": "${TEST_HOST}"})
        assert result["key"] == "myhost"

    def test_list_substitution(self, monkeypatch):
        monkeypatch.setenv("ITEM", "x")
        result = _substitute_env_vars(["${ITEM}", "plain"])
        assert result == ["x", "plain"]

    def test_non_string_passes_through(self):
        assert _substitute_env_vars(123) == 123


class TestMergeDicts:
    """_merge_dicts deeply merges dicts, later values win."""

    def test_empty(self):
        assert _merge_dicts() == {}

    def test_flat_merge(self):
        assert _merge_dicts({"a": 1}, {"a": 2}) == {"a": 2}

    def test_deep_merge(self):
        result = _merge_dicts({"a": {"x": 1}}, {"a": {"y": 2}})
        assert result == {"a": {"x": 1, "y": 2}}

    def test_later_overrides_non_dict(self):
        result = _merge_dicts({"a": 1}, {"a": {"b": 2}})
        assert result == {"a": {"b": 2}}


class TestFilterDataclassKwargs:
    """_filter_dataclass_kwargs keeps only valid field names."""

    def test_filters_unknown_keys(self):
        result = _filter_dataclass_kwargs(AuthConfig, {"jwt_secret": "s", "bogus": 1})
        assert "jwt_secret" in result
        assert "bogus" not in result

    def test_none_data_returns_empty(self):
        assert _filter_dataclass_kwargs(AuthConfig, None) == {}

    def test_non_dict_returns_empty(self):
        assert _filter_dataclass_kwargs(AuthConfig, "not a dict") == {}


# ---------------------------------------------------------------------------
# Sub-config dataclasses defaults
# ---------------------------------------------------------------------------

class TestSubConfigDefaults:
    """Spot-check defaults for each sub-config."""

    def test_redis_defaults(self):
        r = RedisConfig()
        assert r.host == "localhost"
        assert r.port == 6379
        assert r.ttl_seconds == 3600

    def test_postgres_defaults(self):
        p = PostgresConfig()
        assert p.database == "memory_service"
        assert p.pool_size == 10

    def test_qdrant_defaults(self):
        q = QdrantConfig()
        assert q.vector_size == 1024
        assert q.collection_name == "memory_vectors"

    def test_neo4j_defaults(self):
        n = Neo4jConfig()
        assert n.uri == "bolt://localhost:7687"
        assert n.user == "neo4j"

    def test_auth_defaults(self):
        a = AuthConfig()
        assert a.access_token_minutes == 60
        assert a.refresh_token_minutes == 10080

    def test_embedding_defaults(self):
        e = EmbeddingConfig()
        assert e.provider == "ollama"
        assert e.dimension == 1024

    def test_reranker_defaults(self):
        r = RerankerConfig()
        assert r.rerank_mode == "bi_encoder"


class TestOrchestrationDict:
    """ServiceConfig.orchestration_dict helper."""

    def test_returns_dict_when_set(self):
        cfg = ServiceConfig(orchestration=OrchestrationConfig())._apply_defaults()
        d = cfg.orchestration_dict()
        assert isinstance(d, dict)
        assert "request_timeout_seconds" in d

    def test_returns_empty_when_none(self):
        cfg = ServiceConfig()
        assert cfg.orchestration_dict() == {}


class TestToAdapterDict:
    """ServiceConfig.to_adapter_dict helper."""

    def test_includes_embedding_when_set(self):
        cfg = ServiceConfig(embedding=EmbeddingConfig())
        d = cfg.to_adapter_dict()
        assert "embedding" in d

    def test_omits_embedding_when_none(self):
        cfg = ServiceConfig()
        d = cfg.to_adapter_dict()
        assert "embedding" not in d
