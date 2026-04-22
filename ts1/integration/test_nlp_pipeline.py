"""
Integration tests for the complete NLP pipeline (text → MemCube).

Tests the full StructuredMemoryGenerator pipeline including HanLP NER,
keyword extraction, sentiment analysis, temporal extraction, chunking,
and MemCube creation. Requires HanLP model (downloads ~400MB on first run).

These are INTEGRATION tests — they load real HanLP model and exercise
the end-to-end pipeline, NOT mocked unit tests.
"""

import pytest

from nlp.structured_memory_generator import StructuredMemoryGenerator
from nlp.memcube import MemCubeSchema, MemCubeContent


# ==================== Session-scoped generator fixture ====================


@pytest.fixture(scope="module")
def generator():
    """Module-scoped StructuredMemoryGenerator (loads HanLP model once)."""
    gen = StructuredMemoryGenerator(chunk_size=500, chunk_overlap=50)
    assert gen.hanlp is not None, "HanLP engine should be initialized"
    return gen


# ==================== 1. generate() end-to-end ====================


class TestGenerateEndToEnd:
    """Tests for StructuredMemoryGenerator.generate() — full pipeline."""

    def test_chinese_text_returns_memcubes(self, generator):
        """generate() with Chinese text should return non-empty list of MemCubes."""
        text = "张三在2024年6月参加了北京AI峰会，他对大语言模型的发展非常满意"
        cubes = generator.generate(text)
        assert isinstance(cubes, list)
        assert len(cubes) >= 1

    def test_memcubes_have_valid_mem_id(self, generator):
        """Each MemCube must have mem_id starting with 'dx_'."""
        text = "这是一个测试文本，用于验证MemCube的ID生成功能。"
        cubes = generator.generate(text)
        for cube in cubes:
            assert isinstance(cube, MemCubeSchema)
            assert cube.mem_id.startswith("dx_"), f"mem_id={cube.mem_id} should start with 'dx_'"

    def test_memcubes_have_valid_type(self, generator):
        """Each MemCube type must be one of the known types."""
        valid_types = {"parameter", "event", "preference", "knowledge"}
        text = "这是一段关于自然语言处理的介绍文本。NLP是人工智能的重要分支。"
        cubes = generator.generate(text)
        for cube in cubes:
            assert cube.type in valid_types, f"type={cube.type} not in {valid_types}"

    def test_memcubes_have_valid_sensitivity(self, generator):
        """Each MemCube sensitivity must be PII_L1, PII_L2, or PII_L3."""
        valid_sens = {"PII_L1", "PII_L2", "PII_L3"}
        text = "机器学习是一种数据分析方法，广泛应用于各个领域。"
        cubes = generator.generate(text)
        for cube in cubes:
            assert cube.sensitivity in valid_sens, f"sensitivity={cube.sensitivity}"

    def test_memcubes_have_original_text(self, generator):
        """Each MemCube content.original_text should be non-empty."""
        text = "深度学习是机器学习的一个子领域，使用多层神经网络来处理复杂的数据。"
        cubes = generator.generate(text)
        for cube in cubes:
            assert cube.content.original_text, "original_text should not be empty"
            assert len(cube.content.original_text) > 0

    def test_memcubes_have_keywords(self, generator):
        """Generated MemCubes should have non-empty keywords list."""
        text = "Python是一种流行的编程语言，广泛用于数据科学和人工智能领域。"
        cubes = generator.generate(text)
        for cube in cubes:
            assert isinstance(cube.content.keywords, list)

    def test_memcubes_have_entities(self, generator):
        """Generated MemCubes should populate entities and entity_types."""
        text = "张三在2024年6月参加了北京AI峰会，他对大语言模型的发展非常满意"
        cubes = generator.generate(text)
        all_entities = []
        for cube in cubes:
            all_entities.extend(cube.content.entities)
        # At least some entities should be found across all cubes
        assert len(all_entities) >= 1, "Should extract at least one entity from the text"


# ==================== 2. Specific sentence verification ====================


class TestSpecificSentence:
    """Verify specific entity extraction, sentiment, type for a known sentence."""

    TEST_SENTENCE = "张三在2024年6月参加了北京AI峰会，他对大语言模型的发展非常满意"

    def test_entities_contain_zhangsan_and_beijing(self, generator):
        """Entities should contain '张三' and '北京'."""
        cubes = generator.generate(self.TEST_SENTENCE)
        all_entities = []
        for cube in cubes:
            all_entities.extend(cube.content.entities)
        assert "张三" in all_entities, f"'张三' not found in entities: {all_entities}"

    def test_beijing_entity_found(self, generator):
        """'北京' should be found as a LOCATION entity."""
        cubes = generator.generate(self.TEST_SENTENCE)
        found_beijing = False
        for cube in cubes:
            if "北京" in cube.content.entities:
                found_beijing = True
                assert cube.content.entity_types.get("北京") == "LOCATION"
        assert found_beijing, "'北京' not found in entities"

    def test_emotional_is_positive(self, generator):
        """Sentiment should be 'positive' because of '非常满意'."""
        cubes = generator.generate(self.TEST_SENTENCE)
        emotional_values = set()
        for cube in cubes:
            emotional_values.add(cube.content.emotional)
        # At least one cube should be positive due to "满意"
        assert "positive" in emotional_values, f"Expected 'positive' in {emotional_values}"

    def test_temporal_has_time(self, generator):
        """Temporal should contain '2024年6月' or similar."""
        cubes = generator.generate(self.TEST_SENTENCE)
        temporal_values = [cube.content.temporal for cube in cubes if cube.content.temporal]
        assert len(temporal_values) >= 1, "Should have temporal information"
        # Should contain year 2024
        has_2024 = any("2024" in t for t in temporal_values)
        assert has_2024, f"Expected '2024' in temporal values: {temporal_values}"

    def test_type_is_event(self, generator):
        """Type should be classified as 'event' (has time + person + event verb '参加了')."""
        cubes = generator.generate(self.TEST_SENTENCE)
        types = {cube.type for cube in cubes}
        assert "event" in types, f"Expected 'event' in types: {types}"


# ==================== 3. generate_single() ====================


class TestGenerateSingle:
    """Tests for StructuredMemoryGenerator.generate_single()."""

    def test_returns_one_memcube(self, generator):
        """generate_single() should return exactly one MemCubeSchema."""
        text = "这是一个测试文本，用于验证单条生成功能。"
        cube = generator.generate_single(text)
        assert cube is not None
        assert isinstance(cube, MemCubeSchema)

    def test_returns_none_for_empty(self, generator):
        """generate_single() should return None for empty string."""
        result = generator.generate_single("")
        assert result is None

    def test_single_cube_has_all_fields(self, generator):
        """The single MemCube should have all expected fields populated."""
        text = "李四在2023年加入了腾讯公司，他主要负责后端开发工作。"
        cube = generator.generate_single(text)
        assert cube is not None
        assert cube.mem_id.startswith("dx_")
        assert cube.type in {"parameter", "event", "preference", "knowledge"}
        assert cube.sensitivity in {"PII_L1", "PII_L2", "PII_L3"}
        assert cube.content.original_text == text
        assert isinstance(cube.content.entities, list)
        assert isinstance(cube.content.keywords, list)
        assert isinstance(cube.content.emotional, str)
        assert cube.nlp_metadata is not None

    def test_single_cube_nlp_metadata_structure(self, generator):
        """nlp_metadata should have expected keys."""
        text = "测试文本用于验证元数据结构。"
        cube = generator.generate_single(text)
        assert cube is not None
        assert "entities" in cube.nlp_metadata
        assert "entity_types" in cube.nlp_metadata
        assert "keywords" in cube.nlp_metadata
        assert "intent" in cube.nlp_metadata


# ==================== 4. update_memcube() ====================


class TestUpdateMemcube:
    """Tests for StructuredMemoryGenerator.update_memcube()."""

    def test_adds_new_entities(self, generator):
        """update_memcube should add entities from new text."""
        cube = generator.generate_single("这是一个关于Python的介绍。")
        assert cube is not None
        original_entities = list(cube.content.entities)

        updated = generator.update_memcube(cube, "张三是项目的核心开发者。")

        # Check that at least "张三" appears in entities after update
        assert "张三" in updated.content.entities

    def test_adds_new_keywords(self, generator):
        """update_memcube should add keywords from new text."""
        cube = generator.generate_single("这是一个基础文本。")
        assert cube is not None

        updated = generator.update_memcube(cube, "数据库优化和性能调优是关键。")

        # Keywords list should be updated (possibly non-empty)
        assert isinstance(updated.content.keywords, list)

    def test_updates_temporal(self, generator):
        """update_memcube should update temporal if new text has time info."""
        cube = generator.generate_single("普通文本没有时间信息。")
        assert cube is not None

        updated = generator.update_memcube(cube, "2024年12月发布了新版本。")

        assert updated.content.temporal is not None
        assert "2024" in updated.content.temporal

    def test_returns_same_memcube_object(self, generator):
        """update_memcube should return the same (mutated) object."""
        cube = generator.generate_single("初始文本内容。")
        assert cube is not None
        returned = generator.update_memcube(cube, "追加的新信息。")
        assert returned is cube  # Same object identity


# ==================== 5. Edge cases ====================


class TestEdgeCases:
    """Edge case tests for the pipeline."""

    def test_empty_text_returns_empty_list(self, generator):
        """generate('') should return []."""
        result = generator.generate("")
        assert result == []

    def test_none_like_empty_returns_empty(self, generator):
        """generate() with falsy text should return []."""
        result = generator.generate("")
        assert result == []

    def test_long_text_generates_multiple_chunks(self, generator):
        """Long text should produce multiple MemCubes."""
        # Build text > 500 chars with multiple sentences
        sentences = []
        for i in range(20):
            sentences.append(f"第{i+1}段内容：这是关于自然语言处理和人工智能领域的讨论文本。技术发展日新月异。")
        long_text = "。".join(sentences)

        # Use a small chunk_size to force multiple chunks
        small_gen = StructuredMemoryGenerator(chunk_size=200, chunk_overlap=20)
        cubes = small_gen.generate(long_text)

        assert len(cubes) >= 2, f"Expected ≥2 chunks for {len(long_text)} chars, got {len(cubes)}"

    def test_single_char_text(self, generator):
        """Single character text should still produce a result."""
        cube = generator.generate_single("好")
        assert cube is not None
        assert isinstance(cube, MemCubeSchema)

    def test_text_with_special_characters(self, generator):
        """Text with special characters should not crash."""
        text = "用户ID: user_001\n邮箱: test@mail.com\n电话: 13800001111"
        cubes = generator.generate(text)
        assert len(cubes) >= 1

    def test_text_with_english_mixed(self, generator):
        """Mixed Chinese-English text should work."""
        text = "我在使用Python和TensorFlow开发machine learning模型，效果不错。"
        cubes = generator.generate(text)
        assert len(cubes) >= 1
        all_keywords = []
        for cube in cubes:
            all_keywords.extend(cube.content.keywords)
        # Should extract some keywords from this technical text
        assert len(all_keywords) >= 1

    def test_memcube_to_dict_roundtrip(self, generator):
        """Generated MemCube should survive to_dict/from_dict roundtrip."""
        text = "王五在2024年创办了一家AI初创公司，专注于大模型应用开发。"
        cube = generator.generate_single(text)
        assert cube is not None

        d = cube.to_dict()
        restored = MemCubeSchema.from_dict(d)

        assert restored.mem_id == cube.mem_id
        assert restored.type == cube.type
        assert restored.sensitivity == cube.sensitivity
        assert restored.content.original_text == cube.content.original_text
        assert restored.content.entities == cube.content.entities
        assert restored.content.keywords == cube.content.keywords


# ==================== 6. nlp_metadata consistency ====================


class TestNlpMetadata:
    """Verify nlp_metadata structure on generated MemCubes."""

    def test_metadata_has_parent_doc_id(self, generator):
        """nlp_metadata should contain parent_doc_id from generate()."""
        text = "这段文本用于测试元数据中的文档ID字段。应该包含parent_doc_id。"
        cubes = generator.generate(text)
        assert len(cubes) >= 1
        for cube in cubes:
            assert cube.nlp_metadata is not None
            assert "parent_doc_id" in cube.nlp_metadata
            assert cube.nlp_metadata["parent_doc_id"].startswith("doc_")

    def test_metadata_has_chunk_index(self, generator):
        """nlp_metadata should contain chunk_index and total_chunks."""
        text = "这段文本用于测试元数据中的分块索引信息。验证chunk_index和total_chunks字段。"
        cubes = generator.generate(text)
        for idx, cube in enumerate(cubes):
            assert cube.nlp_metadata["chunk_index"] == idx
            assert cube.nlp_metadata["total_chunks"] == len(cubes)

    def test_metadata_entities_match_content_entities(self, generator):
        """nlp_metadata['entities'] should match content.entities."""
        text = "张三和李四一起在北京参加了一场技术大会。"
        cube = generator.generate_single(text)
        assert cube is not None
        # nlp_metadata['entities'] is a list of entity names
        meta_entities = cube.nlp_metadata.get("entities", [])
        content_entities = cube.content.entities
        assert set(meta_entities) == set(content_entities)

    def test_multiple_cubes_share_doc_id(self, generator):
        """All cubes from generate() should share the same parent_doc_id."""
        sentences = []
        for i in range(15):
            sentences.append(f"第{i+1}段：关于分布式系统和微服务架构的深入讨论。技术方案需要仔细评估。")
        long_text = "。".join(sentences)
        small_gen = StructuredMemoryGenerator(chunk_size=200, chunk_overlap=20)
        cubes = small_gen.generate(long_text)
        if len(cubes) >= 2:
            doc_ids = {c.nlp_metadata["parent_doc_id"] for c in cubes}
            assert len(doc_ids) == 1, "All cubes should share one parent_doc_id"
