"""
Task 7: 端到端集成测试
测试新特性: WriteRouter, ConversationAnalyzer, HierarchicalSummarizer
"""

import asyncio
import sys
import os
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))


PASS_COUNT = 0
FAIL_COUNT = 0


def check(label: str, actual, expected, detail: str = ""):
    global PASS_COUNT, FAIL_COUNT
    if actual == expected:
        PASS_COUNT += 1
        print(f"    [PASS] {label}: {expected}")
    else:
        FAIL_COUNT += 1
        print(f"    [FAIL] {label}: expected {expected!r}, got {actual!r}")


async def test_conversation_analyzer():
    print("\n" + "=" * 70)
    print("  ConversationAnalyzer - dialog analysis test")
    print("=" * 70 + "\n")

    from memory_service.services.conversation_analyzer import ConversationAnalyzer

    analyzer = ConversationAnalyzer()

    conv_text = """用户: 我的项目需要使用Python进行数据分析，有什么推荐的库吗？
助手: 对于Python数据分析，我推荐：pandas、numpy、matplotlib、scikit-learn
用户: 主要是销售数据，想做趋势分析和预测
助手: 对于销售数据趋势分析，建议使用pandas读取、matplotlib绘图、scikit-learn预测"""

    print(">> Input: multi-turn dialog text\n")
    print(f"   {conv_text[:100]}...\n")

    is_conv = analyzer.detect_conversation(conv_text)
    check("dialog format detected", is_conv, True)

    turns = analyzer.parse_conversation(conv_text)
    check("parsed into multiple rounds", len(turns) >= 2, True, f"rounds={len(turns)}")

    user_turns = [t for t in turns if t.role == "user"]
    assistant_turns = [t for t in turns if t.role == "assistant"]
    check("has user rounds", len(user_turns) >= 1, True, f"user_rounds={len(user_turns)}")
    check("has assistant rounds", len(assistant_turns) >= 1, True, f"assistant_rounds={len(assistant_turns)}")

    for i, t in enumerate(turns):
        print(f"   Round {t.turn_index}: [{t.role}] {t.content[:60]}...")
    print()

    ctx = analyzer.analyze_context(turns)
    check("has context analysis", ctx is not None, True)
    check("has summary", len(ctx.summary) > 0, True, f"summary={ctx.summary[:60]}...")
    print(f"   Topic drift: {ctx.topic_drift}")
    print(f"   Intent evolution: {ctx.intent_evolution}")
    print()

    plain_text = "This is just a normal paragraph without any dialog structure."
    is_not_conv = analyzer.detect_conversation(plain_text)
    check("plain text is not dialog", is_not_conv, False)


async def test_hierarchical_summarizer():
    print("\n" + "=" * 70)
    print("  HierarchicalSummarizer - hierarchical summarization test")
    print("=" * 70 + "\n")

    from memory_service.services.hierarchical_summarizer import HierarchicalSummarizer

    summarizer = HierarchicalSummarizer()

    chunks = [
        "张三是华为云计算事业部的资深架构师。他负责AI平台的架构设计和优化工作。他于2018年加入华为。",
        "张三目前居住在深圳南山区。他毕业于北京大学计算机科学与技术专业，拥有硕士学位。他的专业技能包括Python、Java和深度学习框架。",
        "张三最近参与了华为云ModelArts平台的升级项目。该项目于2024年3月上线。他的联系方式是zhangsan@huawei.com。",
    ]

    print(">> Input: 3 text chunks\n")
    for i, c in enumerate(chunks):
        print(f"   Chunk {i}: {c[:60]}...")
    print()

    result = summarizer.generate_hierarchical_summary(
        text=" ".join(chunks),
        chunks=chunks,
    )

    check("has document summary", len(result.doc_summary) > 0, True)
    check("chunk summaries count", len(result.chunk_summaries), len(chunks))
    check("total chunks", result.total_chunks, len(chunks))

    print(f"   Document summary: {result.doc_summary}")
    for i, s in enumerate(result.chunk_summaries):
        print(f"   Chunk {i} summary: {s[:80]}...")
    print()


async def test_write_router():
    print("\n" + "=" * 70)
    print("  WriteRouter - write routing test")
    print("=" * 70 + "\n")

    from memory_service.services.write_router import WriteRouter, WriteRouteDecision

    print(">> Test 1: Route decision with all stores available\n")

    class MockEmbedding:
        async def embed_text(self, text):
            return [0.1] * 128

    class MockMidStore:
        pass

    class MockFactStore:
        pass

    class MockQdrantStore:
        pass

    class MockNeo4jStore:
        pass

    full_stores = {
        "mid_term_log_store": MockMidStore(),
        "qdrant_store": MockQdrantStore(),
        "postgres_fact_store": MockFactStore(),
        "neo4j_store": MockNeo4jStore(),
        "redis_store": None,
    }

    router = WriteRouter(stores=full_stores, embedding_adapter=MockEmbedding())

    fact_text = "张三在华为工作，负责AI平台架构设计"
    decision = router.analyze_and_route(content=fact_text)
    print(f"   Input: {fact_text}")
    print(f"   Mem type: {decision.mem_type}")
    print(f"   Target stores: {decision.target_stores}")
    print(f"   Has facts: {decision.has_facts}")
    print(f"   Reasoning: {decision.reasoning}")
    print()

    check("PG-Mid always present", "mid_term_log_store" in decision.target_stores, True)
    check("PG-Fact for knowledge type", "postgres_fact_store" in decision.target_stores, True)

    print(">> Test 2: Event type text with embedding\n")
    event_text = "项目团队昨天完成了ModelArts平台的升级工作"
    decision2 = router.analyze_and_route(content=event_text)
    print(f"   Input: {event_text}")
    print(f"   Mem type: {decision2.mem_type}")
    print(f"   Target stores: {decision2.target_stores}")
    print(f"   Reasoning: {decision2.reasoning}")
    print()

    check("PG-Mid present", "mid_term_log_store" in decision2.target_stores, True)

    print(">> Test 3: Parameter config text\n")
    param_text = "系统超时设置: 30秒，最大连接数: 100"
    decision3 = router.analyze_and_route(content=param_text)
    print(f"   Input: {param_text}")
    print(f"   Mem type: {decision3.mem_type}")
    print(f"   Target stores: {decision3.target_stores}")
    print(f"   Reasoning: {decision3.reasoning}")
    print()

    check("parameter type detected", decision3.mem_type, "parameter")

    print(">> Test 4: Preference text\n")
    pref_text = "我喜欢使用Python进行数据分析，推荐使用pandas库"
    decision4 = router.analyze_and_route(content=pref_text)
    print(f"   Input: {pref_text}")
    print(f"   Mem type: {decision4.mem_type}")
    print(f"   Target stores: {decision4.target_stores}")
    print(f"   Reasoning: {decision4.reasoning}")
    print()

    check("preference type detected", decision4.mem_type, "preference")
    check("Qdrant for preference", "qdrant_store" in decision4.target_stores, True)

    print(">> Test 5: Fallback when stores are None\n")
    empty_router = WriteRouter(stores={
        "mid_term_log_store": None,
        "qdrant_store": None,
        "postgres_fact_store": None,
        "neo4j_store": None,
        "redis_store": None,
    })
    decision5 = empty_router.analyze_and_route(content=param_text)
    print(f"   Input: {param_text}")
    print(f"   Mem type: {decision5.mem_type}")
    print(f"   Target stores: {decision5.target_stores}")
    print()

    check("only PG-Mid when stores unavailable", decision5.target_stores, ["mid_term_log_store"])
    check("parameter type still classified", decision5.mem_type, "parameter")


async def test_structured_memory_generator():
    print("\n" + "=" * 70)
    print("  StructuredMemoryGenerator - chunk correlation test")
    print("=" * 70 + "\n")

    from nlp.structured_memory_generator import StructuredMemoryGenerator

    generator = StructuredMemoryGenerator()

    long_text = (
        "张三是华为云计算事业部的资深架构师。"
        "他负责AI平台的架构设计和优化工作。"
        "他于2018年加入华为，在此之前曾在阿里巴巴工作3年。"
        "张三目前居住在深圳南山区，毕业于北京大学计算机科学与技术专业，拥有硕士学位。"
        "他的专业技能包括Python、Java、云计算架构设计和深度学习框架。"
        "张三最近参与了华为云ModelArts平台的升级项目，该项目于2024年3月上线。"
        "他的联系方式是zhangsan@huawei.com。"
    )

    print(f">> Input: long text ({len(long_text)} chars)\n")

    memcubes = generator.generate(text=long_text, extract_relations=True)

    check("generated memcubes", len(memcubes) >= 1, True, f"count={len(memcubes)}")

    if memcubes:
        first = memcubes[0]
        meta = first.nlp_metadata

        has_parent = "parent_doc_id" in meta
        has_index = "chunk_index" in meta
        has_total = "total_chunks" in meta

        check("has parent_doc_id", has_parent, True)
        check("has chunk_index", has_index, True)
        check("has total_chunks", has_total, True)

        if has_parent:
            doc_id = meta["parent_doc_id"]
            same_doc = all(
                m.nlp_metadata.get("parent_doc_id") == doc_id
                for m in memcubes
                if "parent_doc_id" in m.nlp_metadata
            )
            check("all chunks share same parent_doc_id", same_doc, True)

        if has_total:
            check("total_chunks matches actual count",
                  meta["total_chunks"], len(memcubes))

        has_doc_summary = "doc_summary" in meta
        check("has document-level summary", has_doc_summary, True)
        if has_doc_summary:
            print(f"   Doc summary: {meta['doc_summary'][:80]}...")

        for i, mc in enumerate(memcubes):
            m = mc.nlp_metadata
            chunk_sum = m.get("chunk_summary", "")
            print(f"   Chunk {m.get('chunk_index', i)}: summary={chunk_sum[:60]}...")
        print()


async def main():
    print("\n" + "=" * 70)
    print("  E2E Integration Test - New Feature Verification")
    print("  Time:", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    print("=" * 70)

    await test_conversation_analyzer()
    await test_hierarchical_summarizer()
    await test_write_router()
    await test_structured_memory_generator()

    print("\n" + "=" * 70)
    print("  Test Summary")
    print("=" * 70)
    print(f"  [PASS] {PASS_COUNT}")
    print(f"  [FAIL] {FAIL_COUNT}")
    total = PASS_COUNT + FAIL_COUNT
    if total > 0:
        print(f"  Pass rate: {PASS_COUNT / total * 100:.1f}% ({PASS_COUNT}/{total})")
    if FAIL_COUNT == 0:
        print("\n  All tests passed!")
    else:
        print(f"\n  {FAIL_COUNT} tests failed!")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    asyncio.run(main())
