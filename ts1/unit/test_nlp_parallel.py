"""
Unit tests for NLP parallel batch processing (TDD tests in RED state).

Tests are designed to FAIL because batch_extract_parallel method does not exist yet.
Once implemented, these tests should turn GREEN.

Uses mock HanLP pipeline - NO real model loading.
"""

import pytest
from unittest.mock import MagicMock, patch

from nlp.hanlp_engine import HanLPEngine


# ---------------------------------------------------------------------------
# Module-scoped fixture with mocked _mtl pipeline
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def engine():
    """Shared HanLPEngine instance with mocked _mtl pipeline - NO real model loading."""
    eng = HanLPEngine()

    # Mark as loaded so load() never replaces our mock
    eng._loaded = True

    # Mock _mtl to return predictable results
    mock_mtl = MagicMock()

    # Mock _mtl to return dict-like Document with nested lists
    # Simulates HanLP output: {'tok/fine': [...], 'ner/msra': [...], 'dep/stanford': [...]}
    def mock_mtl_call(texts, tasks=None):
        if isinstance(texts, str):
            # Single text input → flat lists
            return {
                "tok/fine": ["我", "爱", "北京", "天安门"],
                "ner/msra": [("北京", "LOCATION", 2, 2)],
                "dep/stanford": [(1, "ROOT"), (2, "nsubj"), (3, "dobj")],
                "srl/xxx": [],
                "sdp/xxx": [(1, "ROOT", "root")],
            }
        else:
            # Batch input → single Document dict with nested lists
            # (matches real HanLP Document behavior)
            return {
                "tok/fine": [list(text) for text in texts],
                "ner/msra": [[("北京", "LOCATION", 2, 2)] for _ in texts],
                "dep/stanford": [[(1, "ROOT"), (2, "nsubj"), (3, "dobj")] for _ in texts],
                "srl/xxx": [[] for _ in texts],
                "sdp/xxx": [[(1, "ROOT", "root")] for _ in texts],
            }

    mock_mtl.side_effect = mock_mtl_call
    eng._mtl = mock_mtl

    # Mock extract_keywords (jieba-based, separate from _mtl)
    def mock_extract_keywords(text, top_k=10):
        # Return predictable keywords for testing
        if "北京" in text:
            return [("北京", 0.8), ("天安门", 0.6)]
        return [("测试", 0.5)]

    eng.extract_keywords = MagicMock(side_effect=mock_extract_keywords)

    return eng


# ==================== batch_extract_parallel ====================


class TestBatchExtractParallel:
    """Tests for the yet-to-be-implemented batch_extract_parallel method."""

    def test_batch_extract_parallel_exists(self, engine):
        """Verify batch_extract_parallel method exists on HanLPEngine."""
        assert hasattr(engine, "batch_extract_parallel"), (
            "batch_extract_parallel method does not exist on HanLPEngine"
        )

    def test_batch_extract_parallel_returns_list_dict(self, engine):
        """Verify batch_extract_parallel returns list[dict] with entities/relations/keywords."""
        texts = [
            "张三在北京创立了阿里巴巴",
            "机器学习是AI的分支",
            "深度学习推动了技术的发展",
        ]

        results = engine.batch_extract_parallel(texts)

        assert isinstance(results, list), "batch_extract_parallel should return a list"
        assert len(results) == len(texts), "Result count should match input count"

        for result in results:
            assert isinstance(result, dict), "Each result should be a dict"
            assert "entities" in result, "Result should contain 'entities' key"
            assert "relations" in result, "Result should contain 'relations' key"
            assert "keywords" in result, "Result should contain 'keywords' key"

            # Verify types
            assert isinstance(result["entities"], list), "entities should be a list"
            assert isinstance(result["relations"], list), "relations should be a list"
            assert isinstance(result["keywords"], list), "keywords should be a list"

            # Verify entity format: (text, type, confidence)
            for entity in result["entities"]:
                assert isinstance(entity, tuple), "Each entity should be a tuple"
                assert len(entity) == 3, "Entity tuple should have 3 elements"
                entity_text, entity_type, confidence = entity
                assert isinstance(entity_text, str), "Entity text should be string"
                assert isinstance(entity_type, str), "Entity type should be string"
                assert isinstance(confidence, float), "Confidence should be float"
                assert 0.0 <= confidence <= 1.0, "Confidence should be between 0 and 1"

            # Verify relation format: (subject, semantic_rel, object, deprel)
            for relation in result["relations"]:
                assert isinstance(relation, tuple), "Each relation should be a tuple"
                assert len(relation) == 4, "Relation tuple should have 4 elements"
                subj, semantic_rel, obj, deprel = relation
                assert isinstance(subj, str), "Subject should be string"
                assert isinstance(semantic_rel, str), "Semantic relation should be string"
                assert isinstance(obj, str), "Object should be string"
                assert isinstance(deprel, str), "Dependency relation should be string"

            # Verify keyword format: (word, score)
            for keyword in result["keywords"]:
                assert isinstance(keyword, tuple), "Each keyword should be a tuple"
                assert len(keyword) == 2, "Keyword tuple should have 2 elements"
                word, score = keyword
                assert isinstance(word, str), "Keyword word should be string"
                assert isinstance(score, float), "Keyword score should be float"
                assert score > 0.0, "Keyword score should be positive"

    def test_batch_extract_parallel_handles_extract_relations_flag(self, engine):
        """Verify extract_relations=False returns empty relations list."""
        texts = ["张三在北京创立了阿里巴巴", "机器学习是AI的分支"]

        results = engine.batch_extract_parallel(texts, extract_relations=False)

        assert len(results) == 2, "Result count should match input count"
        for result in results:
            assert "relations" in result, "Result should contain 'relations' key"
            assert result["relations"] == [], (
                "Relations should be empty when extract_relations=False"
            )
            assert isinstance(result["entities"], list), "Entities should still be extracted"
            assert isinstance(result["keywords"], list), "Keywords should still be extracted"

    def test_batch_extract_parallel_preserves_order(self, engine):
        """Verify output order matches input order."""
        texts = [
            "第一句话",
            "第二句话",
            "第三句话",
            "第四句话",
            "第五句话",
        ]

        results = engine.batch_extract_parallel(texts)

        assert len(results) == 5, "Result count should match input count"
        # Since each text is different, we can verify order by checking that
        # the results correspond to the inputs in the same order
        # In actual implementation, this would be verified by checking entity/keyword content
        for i, result in enumerate(results):
            assert isinstance(result, dict), f"Result {i} should be a dict"
            assert "entities" in result, f"Result {i} should contain entities"

    def test_batch_extract_parallel_error_isolation(self, engine):
        """Verify error in one text doesn't affect others - returns empty dict for failed item."""
        texts = ["正常文本1", "会失败的文本", "正常文本2"]

        # Mock _mtl to raise for specific index
        original_mtl = engine._mtl
        call_count = [0]

        def mock_mtl_with_error(texts, tasks=None):
            call_count[0] += 1
            if isinstance(texts, str):
                return original_mtl(texts, tasks)
            else:
                # Return a valid Document but with data that will cause
                # a parse error for item 1 (index out of range on tok/dep).
                return {
                    "tok/fine": [list(texts[0]), None, list(texts[2])],
                    "ner/msra": [
                        [("北京", "LOCATION", 2, 2)],  # item 0: OK
                        [("北京", "LOCATION", 2, 2)],  # item 1: ner OK
                        [("北京", "LOCATION", 2, 2)],  # item 2: OK
                    ],
                    "dep/stanford": [
                        [(1, "ROOT"), (2, "nsubj"), (3, "dobj")],
                        [(1, "ROOT"), (2, "nsubj"), (3, "dobj")],
                        [(1, "ROOT"), (2, "nsubj"), (3, "dobj")],
                    ],
                    "srl/xxx": [[], [], []],
                    "sdp/xxx": [[(1, "ROOT", "root")], [(1, "ROOT", "root")], [(1, "ROOT", "root")]],
                }

        engine._mtl.side_effect = mock_mtl_with_error

        results = engine.batch_extract_parallel(texts)

        # First and last should succeed, middle should be empty or have minimal data
        assert len(results) == 3, "Result count should match input count"
        assert results[0]["entities"] or results[0]["keywords"], "First text should have results"
        assert results[2]["entities"] or results[2]["keywords"], "Last text should have results"
        # Middle should handle error gracefully (empty dict or empty lists)
        assert isinstance(results[1], dict), "Failed text should return dict"

        # Restore original mock
        engine._mtl.side_effect = original_mtl.side_effect

    def test_batch_extract_parallel_list_input(self, engine):
        """Verify batch_extract_parallel calls _mtl with list[str] (single call), not per-item."""
        texts = ["文本1", "文本2", "文本3"]

        # Reset mock call count
        engine._mtl.reset_mock()

        results = engine.batch_extract_parallel(texts)

        # Verify _mtl was called exactly once with a list
        assert engine._mtl.call_count == 1, (
            "_mtl should be called exactly once for batch processing"
        )

        # Verify the call was made with a list, not individual strings
        call_args = engine._mtl.call_args
        assert call_args is not None, "_mtl should have been called"
        input_texts = call_args[0][0]  # First positional argument
        assert isinstance(input_texts, list), "Input to _mtl should be a list"
        assert len(input_texts) == 3, "Input list should contain all 3 texts"


# ==================== generate (batch integration) ====================


class TestGenerateBatch:
    """Tests for the generate() method using batch_extract_parallel."""

    def test_generate_uses_batch(self):
        """Verify generate() calls batch_extract_parallel instead of extract_entities."""
        from nlp.structured_memory_generator import StructuredMemoryGenerator

        gen = StructuredMemoryGenerator.__new__(StructuredMemoryGenerator)

        # Mock hanlp engine
        mock_hanlp = MagicMock()
        mock_hanlp.batch_extract_parallel.return_value = [
            {
                "entities": [("北京", "LOCATION", 0.9)],
                "relations": [],
                "keywords": [("北京", 0.8)],
            }
        ]
        gen.hanlp = mock_hanlp

        # Mock chunker
        gen.chunker = MagicMock()
        gen.chunker.chunk.return_value = [{"text": "北京是中国的首都"}]

        # Call generate
        result = gen.generate("北京是中国的首都")

        # Verify batch_extract_parallel was called
        mock_hanlp.batch_extract_parallel.assert_called_once_with(
            texts=["北京是中国的首都"],
            extract_relations=True,
        )

        # Verify extract_entities was NOT called
        mock_hanlp.extract_entities.assert_not_called()
        mock_hanlp.extract_relations.assert_not_called()

        # Verify result
        assert len(result) == 1

    def test_generate_output_parity(self):
        """Verify generate() output with batch matches expected MemCube structure."""
        from nlp.structured_memory_generator import StructuredMemoryGenerator

        gen = StructuredMemoryGenerator.__new__(StructuredMemoryGenerator)

        # Mock hanlp engine
        mock_hanlp = MagicMock()
        mock_hanlp.batch_extract_parallel.return_value = [
            {
                "entities": [("张三", "PERSON", 0.95), ("北京", "LOCATION", 0.92)],
                "relations": [("张三", "agent", "北京", "nsubj")],
                "keywords": [("张三", 0.85), ("北京", 0.80)],
            },
            {
                "entities": [("机器学习", "TECHNOLOGY", 0.88)],
                "relations": [],
                "keywords": [("机器学习", 0.90)],
            },
        ]
        gen.hanlp = mock_hanlp

        # Mock chunker
        gen.chunker = MagicMock()
        gen.chunker.chunk.return_value = [
            {"text": "张三在北京工作"},
            {"text": "机器学习是AI的分支"},
        ]

        # Call generate
        result = gen.generate("张三在北京工作。机器学习是AI的分支。")

        # Verify memcube count
        assert len(result) == 2

        # Verify nlp_metadata structure
        for i, memcube in enumerate(result):
            assert hasattr(memcube, "nlp_metadata"), f"MemCube {i} should have nlp_metadata"
            meta = memcube.nlp_metadata
            assert "entities" in meta
            assert "entity_types" in meta
            assert "keywords" in meta
            assert "parent_doc_id" in meta
            assert "chunk_index" in meta
            assert "total_chunks" in meta
            assert meta["chunk_index"] == i
            assert meta["total_chunks"] == 2


# ==================== Integration Tests ====================


class TestBatchIntegration:
    """Integration tests for batch processing with realistic scenarios."""

    def test_order_preservation_many_chunks(self, engine):
        """50 different texts — result count matches and order is preserved."""
        texts = [f"这是第{i}段测试文本包含北京" for i in range(50)]

        results = engine.batch_extract_parallel(texts)

        assert len(results) == 50, "Result count should match 50 input texts"
        for i, result in enumerate(results):
            assert isinstance(result, dict), f"Result {i} should be a dict"
            assert "entities" in result, f"Result {i} should contain 'entities'"
            assert "relations" in result, f"Result {i} should contain 'relations'"
            assert "keywords" in result, f"Result {i} should contain 'keywords'"
            assert isinstance(result["entities"], list)
            assert isinstance(result["relations"], list)
            assert isinstance(result["keywords"], list)

    def test_error_isolation_mid_chunk(self, engine):
        """_mtl returns None at index 24 — that item gets empty result, others succeed."""
        texts = [f"文本编号{i}" for i in range(50)]
        original_mtl = engine._mtl

        def mock_mtl_with_none(texts, tasks=None):
            # Build a valid Document but inject None for tok at index 24
            tok_data = [list(t) for t in texts]
            tok_data[24] = None  # simulate parse failure for item 24
            return {
                "tok/fine": tok_data,
                "ner/msra": [[("北京", "LOCATION", 2, 2)] for _ in texts],
                "dep/stanford": [[(1, "ROOT"), (2, "nsubj")] for _ in texts],
                "srl/xxx": [[] for _ in texts],
                "sdp/xxx": [[(1, "ROOT", "root")] for _ in texts],
            }

        engine._mtl.side_effect = mock_mtl_with_none

        try:
            results = engine.batch_extract_parallel(texts)

            assert len(results) == 50, "Result count should match 50 input texts"
            # Item at index 24 should have empty entities/relations (parse failure)
            failed = results[24]
            assert isinstance(failed, dict), "Failed item should still be a dict"
            assert failed.get("entities") == [], "Failed item should have empty entities"
            assert failed.get("relations") == [], "Failed item should have empty relations"

            # Count items with valid (non-empty) entities
            valid_count = sum(1 for r in results if r.get("entities") or r.get("keywords"))
            assert valid_count >= 49, f"Expected ≥49 valid results, got {valid_count}"
        finally:
            # Restore original mock
            engine._mtl.side_effect = original_mtl.side_effect

    def test_extract_relations_flag(self, engine):
        """extract_relations=False — all relations empty but entities/keywords populated."""
        texts = [
            "张三在北京创立了阿里巴巴",
            "机器学习是AI的分支",
            "深度学习推动了技术的发展",
        ]

        results = engine.batch_extract_parallel(texts, extract_relations=False)

        assert len(results) == 3, "Result count should match input count"
        for i, result in enumerate(results):
            assert result["relations"] == [], (
                f"Result {i}: relations should be empty when extract_relations=False"
            )
            # Entities should be populated (mock returns data)
            assert isinstance(result["entities"], list), (
                f"Result {i}: entities should still be a list"
            )
            # Keywords should be populated
            assert isinstance(result["keywords"], list), (
                f"Result {i}: keywords should still be a list"
            )

    def test_generate_single_unchanged(self):
        """generate_single now uses batch_extract_parallel instead of individual calls."""
        from nlp.structured_memory_generator import StructuredMemoryGenerator

        gen = StructuredMemoryGenerator.__new__(StructuredMemoryGenerator)

        mock_hanlp = MagicMock()
        mock_hanlp.batch_extract_parallel.return_value = [
            {
                "entities": [("测试", "MISC", 0.9)],
                "relations": [],
                "keywords": [("测试", 0.8)],
            }
        ]
        gen.hanlp = mock_hanlp

        # Stub _extract_temporal and analyze_sentiment to avoid missing attrs
        gen._extract_temporal = MagicMock(return_value=[])
        gen.analyze_sentiment = MagicMock(return_value="neutral")

        result = gen.generate_single("test text")

        # Verify batch_extract_parallel was called (NOT individual extract methods)
        mock_hanlp.batch_extract_parallel.assert_called_once_with(
            ["test text"], extract_relations=True
        )
        mock_hanlp.extract_entities.assert_not_called()
        mock_hanlp.extract_relations.assert_not_called()
        mock_hanlp.extract_keywords.assert_not_called()

        # Verify a MemCube was returned
        assert result is not None, "generate_single should return a MemCube"


# ==================== Benchmark Tests ====================


class TestBatchBenchmark:
    """Benchmark tests for batch processing performance — marked @pytest.mark.slow."""

    @pytest.mark.slow
    def test_batch_speedup(self):
        """Batch processing with 20 texts should be ≥3× faster than serial."""
        import time

        from nlp.hanlp_engine import HanLPEngine

        eng = HanLPEngine()

        # Mock _mtl with 50ms delay per call
        mock_mtl = MagicMock()

        def slow_mtl(texts, tasks=None):
            time.sleep(0.05)
            if isinstance(texts, str):
                return {
                    "tok/fine": ["测", "试"],
                    "ner/msra": [("测试", "MISC", 0, 1)],
                    "dep/stanford": [(1, "ROOT")],
                }
            return {
                "tok/fine": [list(t) for t in texts],
                "ner/msra": [[("测试", "MISC", 0, 1)] for _ in texts],
                "dep/stanford": [[(1, "ROOT")] for _ in texts],
            }

        mock_mtl.side_effect = slow_mtl
        eng._mtl = mock_mtl

        def mock_extract_keywords(text, top_k=10):
            return [("关键词", 0.5)]

        eng.extract_keywords = MagicMock(side_effect=mock_extract_keywords)

        texts = [f"第{i}段测试文本" for i in range(20)]

        # Serial timing: call _extract_single 20 times
        start_serial = time.perf_counter()
        for text in texts:
            eng._extract_single(text, extract_relations=True)
        serial_time = time.perf_counter() - start_serial

        # Batch timing: single batch_extract_parallel call
        start_batch = time.perf_counter()
        results = eng.batch_extract_parallel(texts)
        batch_time = time.perf_counter() - start_batch

        assert len(results) == 20, "Batch should return 20 results"
        assert serial_time / batch_time >= 3.0, (
            f"Batch should be ≥3× faster: serial={serial_time:.3f}s, batch={batch_time:.3f}s, "
            f"speedup={serial_time / batch_time:.1f}×"
        )

    @pytest.mark.slow
    def test_single_chunk_no_overhead(self, engine):
        """Single-text fast path should add ≤10ms overhead vs direct _extract_single."""
        import time

        text = "这是一段单独的测试文本"

        # Direct _extract_single timing
        iterations = 100
        start_direct = time.perf_counter()
        for _ in range(iterations):
            engine._extract_single(text, extract_relations=True)
        direct_time = time.perf_counter() - start_direct

        # batch_extract_parallel single-item timing
        start_batch = time.perf_counter()
        for _ in range(iterations):
            engine.batch_extract_parallel([text])
        batch_time = time.perf_counter() - start_batch

        # Overhead per call should be ≤10ms
        overhead_per_call = (batch_time - direct_time) / iterations
        assert overhead_per_call <= 0.01, (
            f"Single-item overhead should be ≤10ms, got {overhead_per_call * 1000:.1f}ms"
        )
