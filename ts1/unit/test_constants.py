"""Unit tests for memory_service.core.constants module."""

import pytest

from memory_service.core.constants import (
    AuthType,
    DegradationType,
    EventType,
    MemoryType,
    PromotionStatus,
    RecallLayer,
    RequestType,
    ResponseMode,
    TokenPermission,
    VisibilityScope,
    DEFAULTS,
)


# ---------------------------------------------------------------------------
# Enum value tests
# ---------------------------------------------------------------------------

class TestTokenPermission:
    def test_read_value(self):
        assert TokenPermission.READ.value == "tk_read"

    def test_write_value(self):
        assert TokenPermission.WRITE.value == "tk_write"

    def test_rw_value(self):
        assert TokenPermission.RW.value == "tk_rw"

    def test_admin_value(self):
        assert TokenPermission.ADMIN.value == "tk_admin"

    def test_is_str_enum(self):
        assert isinstance(TokenPermission.READ, str)


class TestMemoryType:
    def test_short_term(self):
        assert MemoryType.SHORT_TERM.value == "short_term"

    def test_mid_term_log(self):
        assert MemoryType.MID_TERM_LOG.value == "mid_term_log"

    def test_long_term_vector(self):
        assert MemoryType.LONG_TERM_VECTOR.value == "long_term_vector"

    def test_long_term_graph(self):
        assert MemoryType.LONG_TERM_GRAPH.value == "long_term_graph"

    def test_aliases(self):
        assert MemoryType.EXPLICIT.value == "short_term"
        assert MemoryType.IMPLICIT.value == "mid_term_log"

    def test_count_unique_values(self):
        """str Enum aliases (same value) are counted as one member."""
        assert len(MemoryType) == 5  # 5 unique values (short_term, mid_term_log, long_term_relational, long_term_vector, long_term_graph)


class TestRecallLayer:
    def test_all_layers_present(self):
        names = {e.name for e in RecallLayer}
        assert names == {
            "SHORT_TERM", "MID_TERM",
            "LONG_TERM_VECTOR", "LONG_TERM_RELATIONAL", "LONG_TERM_GRAPH",
        }


class TestRequestType:
    def test_read_equals_query(self):
        assert RequestType.READ.value == "query"
        assert RequestType.QUERY.value == "query"

    def test_write(self):
        assert RequestType.WRITE.value == "write"

    def test_promote(self):
        assert RequestType.PROMOTE.value == "promote"


class TestVisibilityScope:
    def test_all_scopes(self):
        vals = {e.value for e in VisibilityScope}
        assert vals == {"private", "team", "global"}


class TestPromotionStatus:
    def test_all_values(self):
        vals = {e.value for e in PromotionStatus}
        assert "not_promoted" in vals
        assert "promoted" in vals
        assert "partial_promoted" in vals
        assert "failed" in vals


class TestResponseMode:
    def test_all_modes(self):
        names = {e.name for e in ResponseMode}
        assert "AGENT_FRIENDLY" in names
        assert "HUMAN_READABLE" in names
        assert "RAW_JSON" in names
        assert "VERBOSE" in names


class TestDegradationType:
    def test_service_degradation_types(self):
        vals = {e.value for e in DegradationType}
        assert "redis_unavailable" in vals
        assert "postgres_unavailable" in vals
        assert "embedding_failed" in vals


class TestEventType:
    def test_event_types(self):
        vals = {e.value for e in EventType}
        assert "goal_received" in vals
        assert "action_completed" in vals
        assert "error_occurred" in vals


class TestAuthType:
    def test_auth_types(self):
        vals = {e.value for e in AuthType}
        assert vals == {"jwt", "api_key", "token_key"}


# ---------------------------------------------------------------------------
# DEFAULTS dict
# ---------------------------------------------------------------------------

class TestDefaultsDict:
    def test_has_recall_keys(self):
        assert "RECALL_TOP_K" in DEFAULTS
        assert DEFAULTS["RECALL_TOP_K"] == 20

    def test_has_rerank_keys(self):
        assert "RERANK_TOP_K" in DEFAULTS
        assert DEFAULTS["RERANK_ENABLED"] is True

    def test_has_concurrency_keys(self):
        assert "MAX_CONCURRENT_REQUESTS" in DEFAULTS
        assert DEFAULTS["MAX_CONCURRENT_REQUESTS"] == 100

    def test_has_timeout_keys(self):
        assert "REQUEST_TIMEOUT_SECONDS" in DEFAULTS
        assert isinstance(DEFAULTS["REQUEST_TIMEOUT_SECONDS"], float)

    def test_has_fast_path_keys(self):
        assert "FAST_PATH_ENABLED" in DEFAULTS
        assert "FAST_PATH_CACHE_TTL" in DEFAULTS
