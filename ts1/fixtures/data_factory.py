"""
Test data factory for ts1.

Provides reusable Chinese text samples, entity lists, keyword lists,
and helper functions for generating MemCube data.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Chinese text samples
# ---------------------------------------------------------------------------

CHINESE_TEXT_SAMPLES: List[str] = [
    "张三在北京参加了人工智能技术峰会",
    "李四昨天完成了项目报告并提交给王经理审批",
    "华为公司发布了新款芯片，性能提升了百分之三十",
    "上海自贸区今天正式揭牌运营",
    "小王说他最喜欢使用Python进行数据分析",
    "阿里巴巴集团在杭州总部举办了开发者大会",
    "刘教授发表了关于深度学习最新研究成果的论文",
    "中国人民银行宣布降低基准利率零点二五个百分点",
    "这个项目的截止日期是下个月十五号",
    "我们团队决定采用微服务架构重构整个系统",
]

SHORT_CHINESE_TEXTS: List[str] = [
    "今天天气不错",
    "开会讨论方案",
    "部署完成",
    "用户反馈良好",
    "性能优化中",
]

LONG_CHINESE_TEXTS: List[str] = [
    "在昨天的技术评审会议上，张工详细介绍了新系统的架构设计方案，"
    "包括使用Redis作为短期缓存、PostgreSQL存储事件日志、"
    "Qdrant进行向量检索以及Neo4j构建知识图谱的完整技术栈。"
    "与会人员对此方案表示认可，并决定下周开始实施。",

    "根据最新的市场调研报告，中国人工智能产业规模在2025年预计突破5000亿元，"
    "其中自然语言处理和计算机视觉是两大核心领域。"
    "百度、阿里巴巴和腾讯等科技巨头持续加大研发投入，"
    "推动了整个行业的技术进步和商业化落地。",
]

# ---------------------------------------------------------------------------
# Entity lists (entity_text, entity_type)
# ---------------------------------------------------------------------------

PERSON_ENTITIES: List[Tuple[str, str]] = [
    ("张三", "PERSON"),
    ("李四", "PERSON"),
    ("王经理", "PERSON"),
    ("刘教授", "PERSON"),
    ("小王", "PERSON"),
    ("赵工程师", "PERSON"),
]

LOCATION_ENTITIES: List[Tuple[str, str]] = [
    ("北京", "LOCATION"),
    ("上海", "LOCATION"),
    ("杭州", "LOCATION"),
    ("深圳", "LOCATION"),
    ("中关村", "LOCATION"),
]

ORGANIZATION_ENTITIES: List[Tuple[str, str]] = [
    ("华为", "ORGANIZATION"),
    ("阿里巴巴", "ORGANIZATION"),
    ("腾讯", "ORGANIZATION"),
    ("百度", "ORGANIZATION"),
    ("清华大学", "ORGANIZATION"),
]

ALL_ENTITY_TYPES: List[Tuple[str, str]] = (
    PERSON_ENTITIES + LOCATION_ENTITIES + ORGANIZATION_ENTITIES
)

# ---------------------------------------------------------------------------
# Keyword lists
# ---------------------------------------------------------------------------

TECH_KEYWORDS: List[str] = [
    "人工智能", "深度学习", "自然语言处理", "向量数据库",
    "知识图谱", "微服务", "分布式", "高并发",
    "Redis", "PostgreSQL", "Python", "Docker",
]

BUSINESS_KEYWORDS: List[str] = [
    "项目管理", "需求分析", "技术方案", "代码评审",
    "上线部署", "性能优化", "用户反馈", "迭代开发",
]

# ---------------------------------------------------------------------------
# Namespace helpers
# ---------------------------------------------------------------------------

SAMPLE_NAMESPACES: List[str] = [
    "tenant_a/workspace_x/agent_1",
    "tenant_b/team_y/agent_2",
    "default/ws-dev/assistant",
    "acme-corp/research/bot-nlp",
]

# ---------------------------------------------------------------------------
# Factory functions
# ---------------------------------------------------------------------------


def make_memcube_dict(
    text: Optional[str] = None,
    mem_type: str = "knowledge",
    entities: Optional[List[Tuple[str, str]]] = None,
    relations: Optional[List[Tuple[str, str, str]]] = None,
    keywords: Optional[List[str]] = None,
    sensitivity: str = "PII_L3",
    access_policy: str = "public",
    retention: str = "permanent",
) -> Dict[str, Any]:
    """
    Build a MemCube-compatible dict suitable for API calls and store writes.

    All parameters are optional — sensible Chinese defaults are provided.
    """
    if text is None:
        text = CHINESE_TEXT_SAMPLES[0]

    if entities is None:
        entities = [("张三", "PERSON"), ("北京", "LOCATION")]

    if relations is None:
        relations = [("张三", "attended_at", "北京")]

    if keywords is None:
        keywords = ["人工智能", "技术峰会"]

    entity_names = [e[0] for e in entities]
    entity_types = {e[0]: e[1] for e in entities}
    relation_strs = [f"{s}->{r}->{o}" for s, r, o in relations]

    return {
        "mem_id": f"dx_{datetime.now(timezone.utc).strftime('%Y%m%d')}_{uuid.uuid4().hex[:8]}",
        "type": mem_type,
        "access_policy": access_policy,
        "retention": retention,
        "sensitivity": sensitivity,
        "content": {
            "original_text": text,
            "entities": entity_names,
            "entity_types": entity_types,
            "relations": relation_strs,
            "temporal": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "emotional": "neutral",
            "keywords": keywords,
            "summary": None,
        },
        "nlp_metadata": None,
    }


def make_event_dict(
    agent_id: str = "agent_test",
    namespace: str = "default/test/agent",
    event_type: str = "memory_write",
    payload: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build a mid-term log event dict."""
    if payload is None:
        payload = {"text": SHORT_CHINESE_TEXTS[0], "source": "test"}

    return {
        "event_id": uuid.uuid4().hex[:12],
        "agent_id": agent_id,
        "namespace": namespace,
        "event_type": event_type,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "payload": payload,
    }


def make_namespace(
    tenant: str = "test_tenant",
    workspace: str = "test_ws",
    team: Optional[str] = None,
    agent_id: str = "agent_1",
) -> str:
    """Build a namespace string: tenant/workspace[/team]."""
    parts = [tenant, workspace]
    if team:
        parts.append(team)
    return "/".join(parts)


def make_memory_write_payload(
    content: Optional[str] = None,
    namespace: Optional[str] = None,
    agent_id: str = "test_agent",
    memory_type: str = "explicit",
    metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build a request body matching MemoryWriteRequest schema."""
    if content is None:
        content = CHINESE_TEXT_SAMPLES[0]
    if namespace is None:
        namespace = make_namespace()
    if metadata is None:
        metadata = {"source": "ts1_test"}

    return {
        "content": content,
        "namespace": namespace,
        "agent_id": agent_id,
        "memory_type": memory_type,
        "metadata": metadata,
    }
