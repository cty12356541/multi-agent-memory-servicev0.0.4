"""
Unit tests for nlp.memcube — Pure dataclass/logic tests, NO HanLP dependency.

Tests:
- MemCubeSchema construction, to_dict/from_dict roundtrip
- MemCubeContent construction, to_dict/from_dict roundtrip
- add_entity/add_relation/add_keyword deduplication
- classify_mem_type for different text patterns
- assess_sensitivity for PII detection
- create_memcube factory function
"""

import pytest

from nlp.memcube import (
    MemCubeSchema,
    MemCubeContent,
    MemCubeType,
    Sensitivity,
    EmotionalValence,
    classify_mem_type,
    assess_sensitivity,
    create_memcube,
)


# ==================== MemCubeContent ====================

class TestMemCubeContentConstruction:

    def test_default_values(self):
        c = MemCubeContent()
        assert c.original_text == ""
        assert c.entities == []
        assert c.entity_types == {}
        assert c.relations == []
        assert c.temporal is None
        assert c.emotional == "neutral"
        assert c.keywords == []
        assert c.summary is None

    def test_custom_values(self):
        c = MemCubeContent(
            original_text="test",
            entities=["张三"],
            entity_types={"张三": "PERSON"},
            relations=["张三->agent->北京"],
            temporal="2024-01-01",
            emotional="positive",
            keywords=["AI"],
            summary="summary text",
        )
        assert c.original_text == "test"
        assert len(c.entities) == 1
        assert c.temporal == "2024-01-01"
        assert c.summary == "summary text"


class TestMemCubeContentRoundtrip:

    def test_to_dict_from_dict(self):
        c = MemCubeContent(
            original_text="hello",
            entities=["e1"],
            entity_types={"e1": "PER"},
            relations=["a->b->c"],
            temporal="2024-03-15",
            emotional="negative",
            keywords=["k1"],
            summary="sum",
        )
        d = c.to_dict()
        c2 = MemCubeContent.from_dict(d)
        assert c2.original_text == c.original_text
        assert c2.entities == c.entities
        assert c2.entity_types == c.entity_types
        assert c2.relations == c.relations
        assert c2.temporal == c.temporal
        assert c2.emotional == c.emotional
        assert c2.keywords == c.keywords
        assert c2.summary == c.summary

    def test_from_dict_missing_keys_uses_defaults(self):
        c = MemCubeContent.from_dict({})
        assert c.original_text == ""
        assert c.entities == []
        assert c.emotional == "neutral"


# ==================== MemCubeSchema ====================

class TestMemCubeSchemaConstruction:

    def test_default_mem_id_format(self):
        s = MemCubeSchema()
        assert s.mem_id.startswith("dx_")
        assert len(s.mem_id.split("_")) >= 3

    def test_custom_construction(self):
        content = MemCubeContent(original_text="test text")
        s = MemCubeSchema(
            mem_id="dx_test_001",
            type="event",
            access_policy="private",
            retention="30d",
            sensitivity="PII_L2",
            content=content,
        )
        assert s.mem_id == "dx_test_001"
        assert s.type == "event"
        assert s.access_policy == "private"
        assert s.retention == "30d"


class TestMemCubeSchemaRoundtrip:

    def test_to_dict_from_dict(self):
        content = MemCubeContent(
            original_text="roundtrip test",
            entities=["e1", "e2"],
        )
        s = MemCubeSchema(
            type="knowledge",
            content=content,
            nlp_metadata={"key": "val"},
        )
        d = s.to_dict()
        s2 = MemCubeSchema.from_dict(d)
        assert s2.mem_id == s.mem_id
        assert s2.type == s.type
        assert s2.content.original_text == "roundtrip test"
        assert s2.content.entities == ["e1", "e2"]
        assert s2.nlp_metadata == {"key": "val"}


# ==================== Deduplication ====================

class TestAddEntityDedup:

    def test_add_entity_no_duplicate(self):
        s = MemCubeSchema()
        s.add_entity("张三", "PERSON")
        s.add_entity("张三", "PERSON")
        assert s.content.entities.count("张三") == 1

    def test_add_entity_updates_type(self):
        s = MemCubeSchema()
        s.add_entity("北京", "LOCATION")
        assert s.content.entity_types["北京"] == "LOCATION"


class TestAddRelationDedup:

    def test_add_relation_no_duplicate(self):
        s = MemCubeSchema()
        s.add_relation("A", "knows", "B")
        s.add_relation("A", "knows", "B")
        assert len(s.content.relations) == 1

    def test_add_relation_format(self):
        s = MemCubeSchema()
        s.add_relation("X", "belongs_to", "Y")
        assert s.content.relations[0] == "X->belongs_to->Y"


class TestAddKeywordDedup:

    def test_add_keyword_no_duplicate(self):
        s = MemCubeSchema()
        s.add_keyword("AI")
        s.add_keyword("AI")
        assert s.content.keywords.count("AI") == 1

    def test_add_multiple_keywords(self):
        s = MemCubeSchema()
        s.add_keyword("Python")
        s.add_keyword("ML")
        assert len(s.content.keywords) == 2


# ==================== classify_mem_type ====================

class TestClassifyMemType:

    def test_event_with_time_person_verb(self):
        entities = [("张三", "PERSON"), ("阿里巴巴", "ORGANIZATION")]
        text = "张三在2024年参加了AI峰会"
        result = classify_mem_type(text, entities=entities)
        assert result == "event"

    def test_preference(self):
        text = "我喜欢Python编程语言"
        result = classify_mem_type(text)
        assert result == "preference"

    def test_parameter(self):
        text = "设置超时时间为30秒"
        result = classify_mem_type(text)
        assert result == "parameter"

    def test_knowledge_default(self):
        text = "机器学习是人工智能的一个重要分支"
        result = classify_mem_type(text)
        assert result == "knowledge"

    def test_preference_takes_priority_over_knowledge(self):
        text = "我讨厌慢速的网络连接"
        result = classify_mem_type(text)
        assert result == "preference"

    def test_parameter_with_config(self):
        text = "配置Redis连接池的最大数量为50"
        result = classify_mem_type(text)
        assert result == "parameter"

    def test_no_entities_still_classifies(self):
        text = "今天天气很好"
        result = classify_mem_type(text)
        # Has time keyword "今天" but no person/org entity + event verb
        assert isinstance(result, str)


# ==================== assess_sensitivity ====================

class TestAssessSensitivity:

    def test_phone_number_is_l1(self):
        text = "请拨打13812345678联系我"
        result = assess_sensitivity(text)
        assert result == "PII_L1"

    def test_email_is_l1(self):
        text = "发送到 test@example.com 即可"
        result = assess_sensitivity(text)
        assert result == "PII_L1"

    def test_id_card_is_l1(self):
        text = "身份证号 110101199001011234"
        result = assess_sensitivity(text)
        assert result == "PII_L1"

    def test_person_plus_location_is_l2(self):
        entities = [("张三", "PERSON"), ("北京", "LOCATION")]
        text = "张三住在北京"
        result = assess_sensitivity(text, entities=entities)
        assert result == "PII_L2"

    def test_organization_is_l2(self):
        entities = [("阿里巴巴", "ORGANIZATION")]
        text = "阿里巴巴是一家科技公司"
        result = assess_sensitivity(text, entities=entities)
        assert result == "PII_L2"

    def test_generic_is_l3(self):
        text = "今天天气晴朗"
        result = assess_sensitivity(text)
        assert result == "PII_L3"


# ==================== create_memcube factory ====================

class TestCreateMemcube:

    def test_basic_creation(self):
        mc = create_memcube(text="测试文本")
        assert isinstance(mc, MemCubeSchema)
        assert mc.content.original_text == "测试文本"
        assert mc.type == "knowledge"
        assert mc.sensitivity == "PII_L3"

    def test_auto_type_classification(self):
        mc = create_memcube(
            text="我喜欢Python",
            mem_type="auto",
        )
        assert mc.type == "preference"

    def test_auto_sensitivity(self):
        mc = create_memcube(
            text="我的手机号是13812345678",
            sensitivity="auto",
        )
        assert mc.sensitivity == "PII_L1"

    def test_with_entities_and_relations(self):
        entities = [("张三", "PERSON")]
        relations = [("张三", "knows", "李四")]
        mc = create_memcube(
            text="张三认识李四",
            entities=entities,
            relations=relations,
            keywords=["人物关系"],
        )
        assert "张三" in mc.content.entities
        assert mc.content.entity_types["张三"] == "PERSON"
        assert len(mc.content.relations) == 1
        assert "人物关系" in mc.content.keywords

    def test_explicit_type_overrides_auto(self):
        mc = create_memcube(text="我喜欢Python", mem_type="knowledge")
        assert mc.type == "knowledge"

    def test_with_temporal_and_emotional(self):
        mc = create_memcube(
            text="测试",
            temporal="2024-06-01",
            emotional="positive",
        )
        assert mc.content.temporal == "2024-06-01"
        assert mc.content.emotional == "positive"
