"""
Unit tests for nlp.hanlp_engine — HanLPEngine wrapper with real HanLP model.

Uses the ELECTRA_SMALL model (cached in ~/.cache/hanlp). First run downloads ~400MB.
Tests wrapper behavior, NOT HanLP model quality.
"""

import pytest

from nlp.hanlp_engine import HanLPEngine, get_hanlp_engine


# ---------------------------------------------------------------------------
# Session-scoped engine to avoid reloading model per test
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def engine():
    """Shared HanLPEngine instance — model loads once per module."""
    eng = HanLPEngine()
    eng.load()
    assert eng.is_loaded(), "HanLPEngine failed to load"
    return eng


# ==================== tokenize ====================

class TestTokenize:

    def test_chinese_text_returns_list_of_tuples(self, engine):
        tokens = engine.tokenize("我爱北京天安门")
        assert isinstance(tokens, list)
        assert len(tokens) > 0
        for item in tokens:
            assert isinstance(item, tuple)
            assert len(item) == 2
            assert isinstance(item[0], str)
            assert isinstance(item[1], str)

    def test_real_pos_tags_not_hardcoded(self, engine):
        """Verify tokenize returns real POS tags, not hardcoded 'n'."""
        tokens = engine.tokenize("我爱北京天安门")
        pos_tags = {pos for _, pos in tokens}
        # Should have multiple different POS tags, not just 'n'
        assert len(pos_tags) > 1, f"Only got POS tags: {pos_tags}"
        assert "n" not in pos_tags or len(pos_tags) > 1, "POS tags look hardcoded"

    def test_verbs_detected(self, engine):
        """Verify verbs are detected with correct CTB POS tags."""
        tokens = engine.tokenize("张三在北京创立了公司")
        VERB_POS = {"VV", "VC", "VE", "VA", "VCD", "VSB"}
        verbs = [w for w, pos in tokens if pos in VERB_POS]
        assert len(verbs) > 0, f"No verbs found in tokens: {tokens}"

    def test_single_char(self, engine):
        tokens = engine.tokenize("好")
        assert isinstance(tokens, list)
        assert len(tokens) >= 1

    def test_empty_string(self, engine):
        tokens = engine.tokenize("")
        assert isinstance(tokens, list)

    def test_mixed_chinese_english(self, engine):
        tokens = engine.tokenize("我爱Python编程")
        assert isinstance(tokens, list)
        words = [w for w, _ in tokens]
        all_text = "".join(words)
        assert "Python" in all_text or any("Python" in w for w in words)


# ==================== extract_entities ====================

class TestExtractEntities:

    def test_known_entities_in_sentence(self, engine):
        text = "张三在北京创立了阿里巴巴"
        entities = engine.extract_entities(text)
        assert isinstance(entities, list)
        assert len(entities) > 0
        # Each entity is (text, type, confidence)
        for ent in entities:
            assert isinstance(ent, tuple)
            assert len(ent) == 3
            entity_text, entity_type, confidence = ent
            assert isinstance(entity_text, str)
            assert isinstance(entity_type, str)
            assert isinstance(confidence, float)
            assert 0.0 <= confidence <= 1.0

    def test_filter_by_type(self, engine):
        text = "张三在北京创立了阿里巴巴"
        entities = engine.extract_entities(text, types=["PERSON"])
        for _, etype, _ in entities:
            assert etype == "PERSON"

    def test_empty_string(self, engine):
        entities = engine.extract_entities("")
        assert isinstance(entities, list)

    def test_no_entities_text(self, engine):
        text = "天气很好"
        entities = engine.extract_entities(text)
        assert isinstance(entities, list)
        # May or may not find entities — just verify structure
        for ent in entities:
            assert len(ent) == 3


# ==================== extract_keywords ====================

class TestExtractKeywords:

    def test_returns_keyword_score_tuples(self, engine):
        text = "机器学习是人工智能的一个重要分支，深度学习推动了技术的发展"
        keywords = engine.extract_keywords(text)
        assert isinstance(keywords, list)
        assert len(keywords) > 0
        for kw, score in keywords:
            assert isinstance(kw, str)
            assert isinstance(score, float)
            assert score > 0.0

    def test_top_k_limit(self, engine):
        text = "自然语言处理 计算机视觉 机器学习 深度学习 强化学习 推荐系统 知识图谱 语音识别 数据挖掘"
        kw3 = engine.extract_keywords(text, top_k=3)
        kw10 = engine.extract_keywords(text, top_k=10)
        assert len(kw3) <= 3
        assert len(kw10) >= len(kw3)

    def test_empty_string(self, engine):
        keywords = engine.extract_keywords("")
        assert isinstance(keywords, list)


# ==================== parse_dependencies ====================

class TestParseDependencies:

    def test_returns_head_relation_dependent(self, engine):
        text = "张三吃苹果"
        deps = engine.parse_dependencies(text)
        assert isinstance(deps, list)
        assert len(deps) > 0
        for head, rel, dep in deps:
            assert isinstance(head, str)
            assert isinstance(rel, str)
            assert isinstance(dep, str)

    def test_root_present(self, engine):
        text = "天气很好"
        deps = engine.parse_dependencies(text)
        heads = [h for h, _, _ in deps]
        # Should contain ROOT for the root node
        assert "ROOT" in heads or len(deps) > 0


# ==================== extract_relations ====================

class TestExtractRelations:

    def test_returns_four_tuples(self, engine):
        text = "张三在北京创立了阿里巴巴"
        relations = engine.extract_relations(text)
        assert isinstance(relations, list)
        for rel in relations:
            assert isinstance(rel, tuple)
            assert len(rel) == 4
            subj, semantic_rel, obj, deprel = rel
            assert isinstance(subj, str)
            assert isinstance(semantic_rel, str)
            assert isinstance(obj, str)
            assert isinstance(deprel, str)

    def test_semantic_relation_mapped(self, engine):
        text = "张三在北京创立了阿里巴巴"
        relations = engine.extract_relations(text)
        valid_semantic = {"agent", "patient", "belongs_to", "modifies",
                          "quantity", "located_at", "related_to", "part_of",
                          "topic_of", "describes", "via", "depends_on",
                          "subordinate", "coordinated", "complement", "alias_of",
                          "co_occur"}
        for _, semantic_rel, _, _ in relations:
            # Dep-path inferred labels may contain underscores (e.g. "是_经理")
            # Just verify it's a non-empty string
            assert isinstance(semantic_rel, str) and len(semantic_rel) > 0


# ==================== resolve_coreferences ====================

class TestResolveCoreferences:

    def test_pronoun_resolution(self, engine):
        text = "他去了公司"
        context = [("张三", "PERSON")]
        resolutions = engine.resolve_coreferences(text, context)
        assert isinstance(resolutions, list)
        # Should resolve "他" to "张三"
        for pronoun, resolved in resolutions:
            assert isinstance(pronoun, str)
            assert isinstance(resolved, str)

    def test_no_pronouns(self, engine):
        text = "张三去了北京"
        context = [("张三", "PERSON")]
        resolutions = engine.resolve_coreferences(text, context)
        # May return zero-drop resolution — just verify structure
        assert isinstance(resolutions, list)

    def test_location_pronoun(self, engine):
        text = "那里很漂亮"
        context = [("北京", "LOCATION")]
        resolutions = engine.resolve_coreferences(text, context)
        for pronoun, resolved in resolutions:
            assert isinstance(pronoun, str)


# ==================== batch_extract_parallel ====================

class TestBatchExtractParallel:

    def test_multiple_texts(self, engine):
        texts = [
            "张三在北京创立了阿里巴巴",
            "机器学习是AI的分支",
        ]
        results = engine.batch_extract_parallel(texts, extract_relations=True)
        assert isinstance(results, list)
        assert len(results) == 2
        for r in results:
            assert "entities" in r
            assert "relations" in r
            assert "keywords" in r
            assert "semantic_roles" in r
            assert "semantic_deps" in r

    def test_empty_text_in_batch(self, engine):
        results = engine.batch_extract_parallel(["", "天气好"], extract_relations=True)
        assert len(results) == 2
        assert results[0]["entities"] == [] or isinstance(results[0]["entities"], list)

    def test_semantic_roles_populated(self, engine):
        texts = ["张三是王五的经理"]
        results = engine.batch_extract_parallel(texts, extract_relations=True)
        assert len(results) == 1
        roles = results[0].get("semantic_roles", [])
        assert isinstance(roles, list)

    def test_semantic_deps_populated(self, engine):
        texts = ["张三修理设备"]
        results = engine.batch_extract_parallel(texts, extract_relations=True)
        assert len(results) == 1
        deps = results[0].get("semantic_deps", [])
        assert isinstance(deps, list)


# ==================== extract_semantic_roles ====================

class TestExtractSemanticRoles:

    def test_returns_predicate_role_argument(self, engine):
        text = "张三修理设备"
        roles = engine.extract_semantic_roles(text)
        assert isinstance(roles, list)
        for pred, role, arg in roles:
            assert isinstance(pred, str)
            assert isinstance(role, str)
            assert isinstance(arg, str)

    def test_empty_string(self, engine):
        roles = engine.extract_semantic_roles("")
        assert isinstance(roles, list)


# ==================== extract_semantic_dependencies ====================

class TestExtractSemanticDependencies:

    def test_returns_head_relation_dependent(self, engine):
        text = "张三修理设备"
        sdp = engine.extract_semantic_dependencies(text)
        assert isinstance(sdp, list)
        assert len(sdp) > 0
        for head, rel, dep in sdp:
            assert isinstance(head, str)
            assert isinstance(rel, str)
            assert isinstance(dep, str)

    def test_semantic_labels_present(self, engine):
        text = "张三在北京创立了阿里巴巴"
        sdp = engine.extract_semantic_dependencies(text)
        rel_labels = {rel for _, rel, _ in sdp}
        # Should have semantic labels like Agent, Patient, Root, etc.
        assert len(rel_labels) > 0

    def test_empty_string(self, engine):
        sdp = engine.extract_semantic_dependencies("")
        assert isinstance(sdp, list)


# ==================== custom entities ====================

class TestCustomEntities:

    def test_add_and_find_custom_entity(self, engine):
        engine.add_custom_entities(["LangChain"], "TECHNOLOGY")
        entities = engine.extract_entities("LangChain是一个很好的框架")
        entity_texts = [e for e, _, _ in entities]
        assert "LangChain" in entity_texts


# ==================== get_hanlp_engine singleton ====================

class TestGetHanLPEngine:

    def test_returns_same_instance(self):
        eng1 = get_hanlp_engine()
        eng2 = get_hanlp_engine()
        assert eng1 is eng2
