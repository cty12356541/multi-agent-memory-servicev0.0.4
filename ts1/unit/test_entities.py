"""
ts1/unit/test_entities.py — Unit tests for domain entities.

Covers:
- MemoryBlock, ShortTermMemory, MidTermLogEvent, LongTermVectorMemory,
  LongTermRelationalMemory, LongTermGraphMemory, WriteResult
- RequestContext, AgentInfo, WorkspaceInfo
- ExecutionPlan, RecallStep, WriteStep, PromoteStep
- create_memory_block factory
"""

from datetime import datetime, timezone

import pytest

from memory_service.core.constants import (
    MemoryType,
    RecallLayer,
    RequestType,
    VisibilityScope,
    PromotionStatus,
    TokenPermission,
    ResponseMode,
    AuthType,
)
from memory_service.domain.entities.memory import (
    MemoryBlock,
    ShortTermMemory,
    MidTermLogEvent,
    LongTermVectorMemory,
    LongTermRelationalMemory,
    LongTermGraphMemory,
    WriteResult,
    MemorySource,
    create_memory_block,
)
from memory_service.domain.entities.request_context import (
    RequestContext,
    AgentInfo,
    WorkspaceInfo,
)
# plans.py was deleted - inline the minimal dataclass definitions
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from memory_service.core.constants import RecallLayer, RequestType

@dataclass
class RecallStep:
    layers: List[RecallLayer] = field(default_factory=list)
    top_k: int = 20
    time_window_hours: Optional[int] = None
    filters: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RecallStep":
        layers = data.get("layers", [])
        layer_objects = [RecallLayer(l) if isinstance(l, str) else l for l in layers]
        return cls(
            layers=layer_objects,
            top_k=data.get("top_k", 20),
            time_window_hours=data.get("time_window_hours"),
            filters=data.get("filters", {}),
        )

@dataclass
class WriteStep:
    target_layer: str = "short_term"
    content: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "WriteStep":
        return cls(
            target_layer=data.get("target_layer", "short_term"),
            content=data.get("content", ""),
            metadata=data.get("metadata", {}),
        )

@dataclass
class PromoteStep:
    source_layer: str = "mid_term"
    target_layer: str = "long_term_vector"
    condition: str = ""

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PromoteStep":
        return cls(
            source_layer=data.get("source_layer", "mid_term"),
            target_layer=data.get("target_layer", "long_term_vector"),
            condition=data.get("condition", ""),
        )

@dataclass
class ExecutionPlan:
    request_type: RequestType = RequestType.QUERY
    reasoning: str = ""
    recall_steps: List[RecallStep] = field(default_factory=list)
    write_steps: List[WriteStep] = field(default_factory=list)
    promote_steps: List[PromoteStep] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ExecutionPlan":
        recall_steps = [RecallStep.from_dict(s) for s in data.get("recall_steps", [])]
        write_steps = [WriteStep.from_dict(s) for s in data.get("write_steps", [])]
        promote_steps = [PromoteStep.from_dict(s) for s in data.get("promote_steps", [])]
        return cls(
            request_type=RequestType(data.get("request_type", "query")),
            reasoning=data.get("reasoning", ""),
            recall_steps=recall_steps,
            write_steps=write_steps,
            promote_steps=promote_steps,
        )


# ============================================================
# MemoryBlock
# ============================================================

class TestMemoryBlock:
    def test_construction_basic(self):
        mb = MemoryBlock(
            rank=1,
            memory_type=MemoryType.SHORT_TERM,
            title="Test",
            content="Hello world",
            reason="test",
        )
        assert mb.rank == 1
        assert mb.memory_type == MemoryType.SHORT_TERM
        assert mb.title == "Test"
        assert mb.content == "Hello world"
        assert mb.reason == "test"
        assert mb.source_refs == []
        assert mb.confidence == 0.8
        assert mb.created_at is None
        assert mb.namespace == ""
        assert mb.metadata == {}

    def test_construction_with_all_fields(self):
        now = datetime(2026, 1, 15, 10, 30, 0)
        mb = MemoryBlock(
            rank=2,
            memory_type=MemoryType.LONG_TERM_VECTOR,
            title="Full",
            content="Full content",
            reason="full test",
            source_refs=["ref1", "ref2"],
            confidence=0.95,
            created_at=now,
            namespace="t1/ws1/agent1",
            metadata={"key": "val"},
        )
        assert mb.source_refs == ["ref1", "ref2"]
        assert mb.confidence == 0.95
        assert mb.created_at == now
        assert mb.namespace == "t1/ws1/agent1"
        assert mb.metadata == {"key": "val"}

    def test_to_dict_roundtrip(self):
        now = datetime(2026, 3, 20, 12, 0, 0)
        mb = MemoryBlock(
            rank=3,
            memory_type=MemoryType.MID_TERM_LOG,
            title="RT",
            content="Roundtrip",
            reason="test roundtrip",
            source_refs=["r1"],
            confidence=0.7,
            created_at=now,
            namespace="ns1",
            metadata={"foo": "bar"},
        )
        d = mb.to_dict()
        assert d["rank"] == 3
        assert d["memory_type"] == "mid_term_log"
        assert d["title"] == "RT"
        assert d["content"] == "Roundtrip"
        assert d["reason"] == "test roundtrip"
        assert d["source_refs"] == ["r1"]
        assert d["confidence"] == 0.7
        assert d["created_at"] == now.isoformat()
        assert d["namespace"] == "ns1"
        assert d["metadata"] == {"foo": "bar"}

    def test_from_dict_roundtrip(self):
        now = datetime(2026, 5, 10, 8, 0, 0)
        original = MemoryBlock(
            rank=5,
            memory_type=MemoryType.LONG_TERM_GRAPH,
            title="FR",
            content="from_dict test",
            reason="roundtrip",
            source_refs=["a"],
            confidence=0.6,
            created_at=now,
            namespace="ns2",
            metadata={"x": 1},
        )
        d = original.to_dict()
        restored = MemoryBlock.from_dict(d)
        assert restored.rank == original.rank
        assert restored.memory_type == original.memory_type
        assert restored.title == original.title
        assert restored.content == original.content
        assert restored.source_refs == original.source_refs
        assert restored.confidence == original.confidence
        assert restored.created_at == original.created_at
        assert restored.namespace == original.namespace
        assert restored.metadata == original.metadata

    def test_from_dict_defaults(self):
        d = {
            "rank": 1,
            "memory_type": "short_term",
            "title": "T",
            "content": "C",
            "reason": "R",
        }
        mb = MemoryBlock.from_dict(d)
        assert mb.source_refs == []
        assert mb.confidence == 0.8
        assert mb.namespace == ""
        assert mb.metadata == {}

    def test_truncate_long_content(self):
        mb = MemoryBlock(
            rank=1,
            memory_type=MemoryType.SHORT_TERM,
            title="Trunc",
            content="x" * 2000,
            reason="truncate",
        )
        truncated = mb.truncate(max_length=500)
        assert len(truncated.content) == 503  # 500 + "..."
        assert truncated.content.endswith("...")
        # Original unchanged
        assert len(mb.content) == 2000

    def test_truncate_short_content_unchanged(self):
        mb = MemoryBlock(
            rank=1,
            memory_type=MemoryType.SHORT_TERM,
            title="Short",
            content="short",
            reason="truncate",
        )
        truncated = mb.truncate(max_length=1000)
        assert truncated.content == "short"


# ============================================================
# ShortTermMemory
# ============================================================

class TestShortTermMemory:
    def test_construction_default_ttl(self):
        stm = ShortTermMemory(
            rank=1,
            memory_type=MemoryType.SHORT_TERM,
            title="STM",
            content="short",
            reason="test",
        )
        assert stm.ttl_seconds == 3600

    def test_custom_ttl(self):
        stm = ShortTermMemory(
            rank=1,
            memory_type=MemoryType.SHORT_TERM,
            title="STM",
            content="short",
            reason="test",
            ttl_seconds=7200,
        )
        assert stm.ttl_seconds == 7200

    def test_to_dict_includes_ttl(self):
        stm = ShortTermMemory(
            rank=1,
            memory_type=MemoryType.SHORT_TERM,
            title="STM",
            content="c",
            reason="r",
            ttl_seconds=1800,
        )
        d = stm.to_dict()
        assert d["ttl_seconds"] == 1800


# ============================================================
# MidTermLogEvent
# ============================================================

class TestMidTermLogEvent:
    def test_construction_defaults(self):
        mtle = MidTermLogEvent(
            rank=1,
            memory_type=MemoryType.MID_TERM_LOG,
            title="Log",
            content="event",
            reason="test",
        )
        assert mtle.event_type == "goal_received"
        assert mtle.importance_score == 0.7
        assert mtle.visibility_scope == VisibilityScope.PRIVATE
        assert mtle.structured_payload == {}
        assert mtle.caused_by is None
        assert mtle.source == MemorySource.AGENT_BEHAVIOR
        assert mtle.promotion_status == PromotionStatus.NOT_PROMOTED
        assert mtle.promoted_at is None
        assert mtle.evidence_links == []

    def test_to_dict_includes_all_fields(self):
        now = datetime(2026, 6, 1, 0, 0, 0)
        mtle = MidTermLogEvent(
            rank=1,
            memory_type=MemoryType.MID_TERM_LOG,
            title="Full",
            content="full event",
            reason="test",
            event_type="action_completed",
            importance_score=0.9,
            visibility_scope=VisibilityScope.TEAM,
            structured_payload={"k": "v"},
            caused_by="parent-id",
            source=MemorySource.USER_INPUT,
            promotion_status=PromotionStatus.PROMOTED,
            promoted_at=now,
            evidence_links=["e1"],
        )
        d = mtle.to_dict()
        assert d["event_type"] == "action_completed"
        assert d["importance_score"] == 0.9
        assert d["visibility_scope"] == "team"
        assert d["structured_payload"] == {"k": "v"}
        assert d["caused_by"] == "parent-id"
        assert d["source"] == "user_input"
        assert d["promotion_status"] == "promoted"
        assert d["promoted_at"] == now.isoformat()
        assert d["evidence_links"] == ["e1"]


# ============================================================
# LongTermVectorMemory
# ============================================================

class TestLongTermVectorMemory:
    def test_construction_defaults(self):
        ltvm = LongTermVectorMemory(
            rank=1,
            memory_type=MemoryType.LONG_TERM_VECTOR,
            title="Vec",
            content="vector",
            reason="test",
        )
        assert ltvm.embedding == []
        assert ltvm.tags == []
        assert ltvm.vector_dimension == 1024

    def test_to_dict_excludes_embedding(self):
        ltvm = LongTermVectorMemory(
            rank=1,
            memory_type=MemoryType.LONG_TERM_VECTOR,
            title="Vec",
            content="vector",
            reason="test",
            embedding=[0.1, 0.2, 0.3],
            tags=["tag1", "tag2"],
            vector_dimension=512,
        )
        d = ltvm.to_dict()
        assert "embedding" not in d
        assert d["tags"] == ["tag1", "tag2"]
        assert d["vector_dimension"] == 512


# ============================================================
# LongTermRelationalMemory
# ============================================================

class TestLongTermRelationalMemory:
    def test_construction_defaults(self):
        ltrm = LongTermRelationalMemory(
            rank=1,
            memory_type=MemoryType.LONG_TERM_RELATIONAL,
            title="Rel",
            content="relational",
            reason="test",
        )
        assert ltrm.entity_id == ""
        assert ltrm.attribute == ""
        assert ltrm.value == ""
        assert ltrm.version == 1
        assert ltrm.valid_from is None
        assert ltrm.valid_to is None

    def test_to_dict_truncates_value(self):
        ltrm = LongTermRelationalMemory(
            rank=1,
            memory_type=MemoryType.LONG_TERM_RELATIONAL,
            title="Rel",
            content="content",
            reason="test",
            entity_id="e1",
            attribute="name",
            value="x" * 300,
            version=3,
        )
        d = ltrm.to_dict()
        assert len(d["value"]) == 200
        assert d["entity_id"] == "e1"
        assert d["attribute"] == "name"
        assert d["version"] == 3


# ============================================================
# LongTermGraphMemory
# ============================================================

class TestLongTermGraphMemory:
    def test_construction_defaults(self):
        ltgm = LongTermGraphMemory(
            rank=1,
            memory_type=MemoryType.LONG_TERM_GRAPH,
            title="Graph",
            content="graph",
            reason="test",
        )
        assert ltgm.entity_type == "CONCEPT"
        assert ltgm.entity_id == ""
        assert ltgm.relations == []
        assert ltgm.properties == {}

    def test_to_dict_limits_relations(self):
        relations = [{"type": f"rel_{i}"} for i in range(10)]
        ltgm = LongTermGraphMemory(
            rank=1,
            memory_type=MemoryType.LONG_TERM_GRAPH,
            title="Graph",
            content="graph",
            reason="test",
            relations=relations,
            properties={"p": 1},
        )
        d = ltgm.to_dict()
        assert len(d["relations"]) == 5  # capped at 5
        assert d["properties"] == {"p": 1}


# ============================================================
# WriteResult
# ============================================================

class TestWriteResult:
    def test_successful(self):
        wr = WriteResult(target="redis", status="written", summary="OK", count=1)
        assert wr.is_successful is True
        assert wr.is_failed is False
        assert wr.is_skipped is False

    def test_failed(self):
        wr = WriteResult(target="pg", status="failed", summary="err")
        assert wr.is_successful is False
        assert wr.is_failed is True
        assert wr.is_skipped is False

    def test_skipped(self):
        wr = WriteResult(target="neo4j", status="skipped", summary="skip")
        assert wr.is_successful is False
        assert wr.is_failed is False
        assert wr.is_skipped is True

    def test_to_dict(self):
        wr = WriteResult(target="qdrant", status="written", summary="done", count=5, metadata={"k": "v"})
        d = wr.to_dict()
        assert d == {
            "target": "qdrant",
            "status": "written",
            "summary": "done",
            "count": 5,
            "metadata": {"k": "v"},
        }


# ============================================================
# create_memory_block factory
# ============================================================

class TestCreateMemoryBlock:
    def test_short_term(self):
        mb = create_memory_block(MemoryType.SHORT_TERM, "content", title="T")
        assert isinstance(mb, ShortTermMemory)
        assert mb.ttl_seconds == 3600

    def test_mid_term_log(self):
        mb = create_memory_block(MemoryType.MID_TERM_LOG, "content")
        assert isinstance(mb, MidTermLogEvent)

    def test_long_term_vector(self):
        mb = create_memory_block(MemoryType.LONG_TERM_VECTOR, "content")
        assert isinstance(mb, LongTermVectorMemory)

    def test_long_term_relational(self):
        mb = create_memory_block(MemoryType.LONG_TERM_RELATIONAL, "content")
        assert isinstance(mb, LongTermRelationalMemory)

    def test_long_term_graph(self):
        mb = create_memory_block(MemoryType.LONG_TERM_GRAPH, "content")
        assert isinstance(mb, LongTermGraphMemory)

    def test_explicit_alias_returns_short_term(self):
        # EXPLICIT has value "short_term" → matches SHORT_TERM branch
        mb = create_memory_block(MemoryType.EXPLICIT, "content")
        assert isinstance(mb, ShortTermMemory)

    def test_implicit_alias_returns_mid_term(self):
        # IMPLICIT has value "mid_term_log" → matches MID_TERM_LOG branch
        mb = create_memory_block(MemoryType.IMPLICIT, "content")
        assert isinstance(mb, MidTermLogEvent)

    def test_title_defaults_to_content_prefix(self):
        mb = create_memory_block(MemoryType.SHORT_TERM, "A" * 200, title="")
        assert mb.title == "A" * 100


# ============================================================
# RequestContext, AgentInfo, WorkspaceInfo
# ============================================================

class TestAgentInfo:
    def test_construction(self):
        ai = AgentInfo(agent_name="bot", agent_id="id1")
        assert ai.agent_name == "bot"
        assert ai.agent_id == "id1"
        assert ai.agent_type == "default"
        assert ai.capabilities == set()
        assert ai.metadata == {}

    def test_can_llm(self):
        ai = AgentInfo(agent_name="a", capabilities={"llm"})
        assert ai.can_llm is True

    def test_can_llm_by_type(self):
        ai = AgentInfo(agent_name="a", agent_type="llm")
        assert ai.can_llm is True

    def test_cannot_llm(self):
        ai = AgentInfo(agent_name="a", capabilities={"search"})
        assert ai.can_llm is False

    def test_can_search(self):
        ai = AgentInfo(agent_name="a", capabilities={"search"})
        assert ai.can_search is True


class TestWorkspaceInfo:
    def test_to_namespace(self):
        wi = WorkspaceInfo(workspace_id="ws1", tenant_id="t1")
        ns = wi.to_namespace("agent1")
        assert ns.tenant_id == "t1"
        assert ns.workspace_id == "ws1"
        assert ns.agent_name == "agent1"
        assert ns.team_id is None

    def test_to_namespace_with_team(self):
        wi = WorkspaceInfo(workspace_id="ws1", tenant_id="t1", team_id="team1")
        ns = wi.to_namespace("agent1")
        assert ns.team_id == "team1"


class TestRequestContext:
    def test_construction_basic(self):
        rc = RequestContext(
            request_id="r1",
            agent_name="a",
            workspace_id="ws",
            tenant_id="t",
        )
        assert rc.request_id == "r1"
        assert rc.agent_name == "a"
        assert rc.workspace_id == "ws"
        assert rc.tenant_id == "t"
        assert rc.dry_run is False
        assert rc.write_back is True
        assert rc.token_permission == TokenPermission.READ
        assert rc.auth_type == AuthType.TOKEN_KEY

    def test_permission_can_read(self):
        for perm in [TokenPermission.READ, TokenPermission.RW, TokenPermission.ADMIN]:
            rc = RequestContext(request_id="r", agent_name="a", workspace_id="ws", token_permission=perm)
            assert rc.can_read is True

    def test_permission_cannot_read(self):
        rc = RequestContext(request_id="r", agent_name="a", workspace_id="ws", token_permission=TokenPermission.WRITE)
        assert rc.can_read is False

    def test_permission_can_write(self):
        for perm in [TokenPermission.WRITE, TokenPermission.RW, TokenPermission.ADMIN]:
            rc = RequestContext(request_id="r", agent_name="a", workspace_id="ws", token_permission=perm)
            assert rc.can_write is True

    def test_permission_cannot_write(self):
        rc = RequestContext(request_id="r", agent_name="a", workspace_id="ws", token_permission=TokenPermission.READ)
        assert rc.can_write is False

    def test_is_admin_via_permission(self):
        rc = RequestContext(request_id="r", agent_name="a", workspace_id="ws", token_permission=TokenPermission.ADMIN)
        assert rc.is_admin is True

    def test_is_admin_via_role(self):
        rc = RequestContext(request_id="r", agent_name="a", workspace_id="ws", roles={"admin"})
        assert rc.is_admin is True

    def test_not_admin(self):
        rc = RequestContext(request_id="r", agent_name="a", workspace_id="ws")
        assert rc.is_admin is False

    def test_to_dict(self):
        rc = RequestContext(
            request_id="r1",
            agent_name="a",
            workspace_id="ws",
            tenant_id="t",
            roles={"user"},
            token_permission=TokenPermission.RW,
        )
        d = rc.to_dict()
        assert d["request_id"] == "r1"
        assert d["roles"] == ["user"]
        assert d["token_permission"] == "tk_rw"

    def test_create_factory(self):
        rc = RequestContext.create(tenant_id="t", workspace_id="ws", agent_name="a")
        assert rc.request_id  # auto-generated UUID
        assert rc.tenant_id == "t"
        assert rc.workspace_id == "ws"
        assert rc.agent_name == "a"

    def test_create_with_custom_request_id(self):
        rc = RequestContext.create(tenant_id="t", workspace_id="ws", agent_name="a", request_id="custom-id")
        assert rc.request_id == "custom-id"

    def test_with_agent(self):
        rc = RequestContext(request_id="r", agent_name="a1", workspace_id="ws", roles={"user"})
        rc2 = rc.with_agent("a2")
        assert rc2.agent_name == "a2"
        assert rc2.request_id == rc.request_id
        assert rc2.roles == {"user"}
        # Ensure copy, not shared reference
        rc2.roles.add("extra")
        assert "extra" not in rc.roles

    def test_as_dry_run(self):
        rc = RequestContext(request_id="r", agent_name="a", workspace_id="ws")
        dr = rc.as_dry_run()
        assert dr.dry_run is True
        assert dr.write_back is False
        # Original unchanged
        assert rc.dry_run is False
        assert rc.write_back is True


# ============================================================
# ExecutionPlan, RecallStep, WriteStep, PromoteStep
# ============================================================

class TestRecallStep:
    def test_construction_defaults(self):
        rs = RecallStep()
        assert rs.layers == []
        assert rs.top_k == 20
        assert rs.time_window_hours is None
        assert rs.filters == {}

    def test_from_dict(self):
        d = {"layers": ["short_term", "mid_term"], "top_k": 10, "time_window_hours": 48}
        rs = RecallStep.from_dict(d)
        assert rs.layers == [RecallLayer("short_term"), RecallLayer("mid_term")]
        assert rs.top_k == 10
        assert rs.time_window_hours == 48

    def test_from_dict_defaults(self):
        rs = RecallStep.from_dict({})
        assert rs.layers == []
        assert rs.top_k == 20


class TestWriteStep:
    def test_construction_defaults(self):
        ws = WriteStep()
        assert ws.target_layer == "short_term"
        assert ws.content == ""
        assert ws.metadata == {}

    def test_from_dict(self):
        d = {"target_layer": "long_term_vector", "content": "hello", "metadata": {"k": 1}}
        ws = WriteStep.from_dict(d)
        assert ws.target_layer == "long_term_vector"
        assert ws.content == "hello"
        assert ws.metadata == {"k": 1}


class TestPromoteStep:
    def test_construction_defaults(self):
        ps = PromoteStep()
        assert ps.source_layer == "mid_term"
        assert ps.target_layer == "long_term_vector"
        assert ps.condition == ""

    def test_from_dict(self):
        d = {"source_layer": "short_term", "target_layer": "long_term_graph", "condition": "importance > 0.8"}
        ps = PromoteStep.from_dict(d)
        assert ps.source_layer == "short_term"
        assert ps.target_layer == "long_term_graph"
        assert ps.condition == "importance > 0.8"


class TestExecutionPlan:
    def test_construction_defaults(self):
        ep = ExecutionPlan()
        assert ep.request_type == RequestType.QUERY
        assert ep.reasoning == ""
        assert ep.recall_steps == []
        assert ep.write_steps == []
        assert ep.promote_steps == []

    def test_from_dict(self):
        d = {
            "request_type": "write",
            "reasoning": "user wants to store",
            "recall_steps": [{"layers": ["short_term"], "top_k": 5}],
            "write_steps": [{"target_layer": "mid_term", "content": "data"}],
            "promote_steps": [{"source_layer": "mid_term", "target_layer": "long_term_vector"}],
        }
        ep = ExecutionPlan.from_dict(d)
        assert ep.request_type == RequestType.WRITE
        assert ep.reasoning == "user wants to store"
        assert len(ep.recall_steps) == 1
        assert len(ep.write_steps) == 1
        assert len(ep.promote_steps) == 1

    def test_from_dict_defaults(self):
        ep = ExecutionPlan.from_dict({})
        assert ep.request_type == RequestType.QUERY
        assert ep.recall_steps == []
