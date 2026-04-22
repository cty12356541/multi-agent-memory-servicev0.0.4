"""Unit tests for memory_service.core.namespace module."""

import pytest

from memory_service.core.namespace import (
    Namespace,
    NamespaceBuilder,
    NamespaceFormat,
    create_namespace,
    parse_namespace,
)


# ---------------------------------------------------------------------------
# Namespace frozen dataclass
# ---------------------------------------------------------------------------

class TestNamespaceConstruction:
    def test_basic_construction(self):
        ns = Namespace(tenant_id="t1", workspace_id="ws1", agent_name="a1")
        assert ns.tenant_id == "t1"
        assert ns.workspace_id == "ws1"
        assert ns.agent_name == "a1"

    def test_frozen(self):
        ns = Namespace(tenant_id="t1", workspace_id="ws1", agent_name="a1")
        with pytest.raises(AttributeError):
            ns.tenant_id = "changed"

    def test_optional_fields_default_none(self):
        ns = Namespace(tenant_id="t1", workspace_id="ws1", agent_name="a1")
        assert ns.team_id is None
        assert ns.scope_id is None


# ---------------------------------------------------------------------------
# to_key
# ---------------------------------------------------------------------------

class TestToKey:
    def test_standard_format(self):
        ns = Namespace(tenant_id="t1", workspace_id="ws1", agent_name="a1")
        assert ns.to_key() == "t1/ws1/a1"

    def test_with_team_format(self):
        ns = Namespace(tenant_id="t1", workspace_id="ws1", agent_name="a1", team_id="teamX")
        assert ns.to_key(NamespaceFormat.WITH_TEAM) == "t1/ws1/teamX/a1"

    def test_with_scope_format(self):
        ns = Namespace(tenant_id="t1", workspace_id="ws1", agent_name="a1", scope_id="scopeY")
        assert ns.to_key(NamespaceFormat.WITH_SCOPE) == "t1/ws1/scopeY/a1"

    def test_full_format_with_all(self):
        ns = Namespace(
            tenant_id="t1", workspace_id="ws1", agent_name="a1",
            team_id="teamX", scope_id="scopeY",
        )
        assert ns.to_key(NamespaceFormat.FULL) == "t1/ws1/teamX/scopeY/a1"

    def test_full_format_without_optional(self):
        ns = Namespace(tenant_id="t1", workspace_id="ws1", agent_name="a1")
        assert ns.to_key(NamespaceFormat.FULL) == "t1/ws1/a1"


# ---------------------------------------------------------------------------
# Storage-specific key methods
# ---------------------------------------------------------------------------

class TestStorageKeys:
    def test_redis_prefix(self):
        ns = Namespace(tenant_id="t1", workspace_id="ws1", agent_name="a1")
        assert ns.to_redis_prefix() == "memory:t1/ws1/a1"

    def test_postgres_schema(self):
        ns = Namespace(tenant_id="my-tenant", workspace_id="my-workspace", agent_name="a1")
        assert ns.to_postgres_schema() == "tenant_my_tenant_my_workspace"

    def test_qdrant_collection(self):
        ns = Namespace(tenant_id="t1", workspace_id="ws1", agent_name="a1")
        assert ns.to_qdrant_collection() == "t1_ws1_vectors"

    def test_neo4j_label(self):
        ns = Namespace(tenant_id="my-tenant", workspace_id="my-workspace", agent_name="a1")
        assert ns.to_neo4j_label() == "mytenantmyworkspace"


# ---------------------------------------------------------------------------
# with_agent / with_team
# ---------------------------------------------------------------------------

class TestWithMethods:
    def test_with_agent_returns_new(self):
        ns1 = Namespace(tenant_id="t1", workspace_id="ws1", agent_name="a1")
        ns2 = ns1.with_agent("a2")
        assert ns2.agent_name == "a2"
        assert ns1.agent_name == "a1"  # original unchanged

    def test_with_team_returns_new(self):
        ns1 = Namespace(tenant_id="t1", workspace_id="ws1", agent_name="a1")
        ns2 = ns1.with_team("teamX")
        assert ns2.team_id == "teamX"
        assert ns1.team_id is None


# ---------------------------------------------------------------------------
# from_key (parsing)
# ---------------------------------------------------------------------------

class TestFromKey:
    def test_standard_key(self):
        ns = Namespace.from_key("t1/ws1/a1")
        assert ns.tenant_id == "t1"
        assert ns.workspace_id == "ws1"
        assert ns.agent_name == "a1"

    def test_key_with_team(self):
        ns = Namespace.from_key("t1/ws1/teamX/a1")
        assert ns.team_id == "teamX"
        assert ns.scope_id is None

    def test_key_with_scope_keyword(self):
        ns = Namespace.from_key("t1/ws1/private/a1")
        assert ns.scope_id == "private"
        assert ns.team_id is None

    def test_full_key(self):
        ns = Namespace.from_key("t1/ws1/teamX/scopeY/a1")
        assert ns.team_id == "teamX"
        assert ns.scope_id == "scopeY"

    def test_invalid_key_too_short(self):
        with pytest.raises(ValueError, match="Invalid namespace key"):
            Namespace.from_key("only/two")

    def test_roundtrip_standard(self):
        original = Namespace(tenant_id="t1", workspace_id="ws1", agent_name="a1")
        parsed = Namespace.from_key(original.to_key())
        assert parsed.tenant_id == original.tenant_id
        assert parsed.workspace_id == original.workspace_id
        assert parsed.agent_name == original.agent_name


# ---------------------------------------------------------------------------
# NamespaceBuilder
# ---------------------------------------------------------------------------

class TestNamespaceBuilder:
    def test_fluent_api(self):
        ns = (
            NamespaceBuilder()
            .tenant("t1")
            .workspace("ws1")
            .agent("a1")
            .build()
        )
        assert ns.tenant_id == "t1"
        assert ns.workspace_id == "ws1"
        assert ns.agent_name == "a1"

    def test_with_team_and_scope(self):
        ns = (
            NamespaceBuilder()
            .tenant("t1")
            .workspace("ws1")
            .team("teamX")
            .scope("scopeY")
            .agent("a1")
            .build()
        )
        assert ns.team_id == "teamX"
        assert ns.scope_id == "scopeY"

    def test_missing_required_raises(self):
        with pytest.raises(ValueError, match="required"):
            NamespaceBuilder().tenant("t1").build()

    def test_constructor_args(self):
        ns = NamespaceBuilder(tenant_id="t1", workspace_id="ws1").agent("a1").build()
        assert ns.tenant_id == "t1"


# ---------------------------------------------------------------------------
# Convenience functions
# ---------------------------------------------------------------------------

class TestConvenienceFunctions:
    def test_create_namespace(self):
        ns = create_namespace("t1", "ws1", "a1", team_id="teamX")
        assert ns.team_id == "teamX"

    def test_parse_namespace(self):
        ns = parse_namespace("t1/ws1/a1")
        assert ns.tenant_id == "t1"
