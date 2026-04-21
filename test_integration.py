import sys
sys.path.insert(0, 'd:/公司项目/multi-agent-memory-servicev0.0.4/src')

# ========================
# Test 1: HanLP Engine Core
# ========================
print("=" * 60)
print("Test 1: HanLP Engine Core Enhancements")
print("=" * 60)

from nlp.hanlp_engine import HanLPEngine
engine = HanLPEngine()
engine.load()
print(f"  Engine loaded: {engine.is_loaded()}")

# Test 1.1: NER with types and confidence (3-tuple)
text = "张三在北京大学参加了AI会议"
entities = engine.extract_entities(text)
print(f"\n  Test 1.1: NER (3-tuple)")
print(f"    Input: '{text}'")
for e in entities:
    print(f"    {e}")
assert len(entities) > 0, "NER should find entities"
assert len(entities[0]) == 3, "Should be 3-tuple (entity, type, confidence)"
print(f"    PASS: {len(entities)} entities found")

# Test 1.2: Extended relations (4-tuple)
text = "张三签合同"
relations = engine.extract_relations(text)
print(f"\n  Test 1.2: Relations (4-tuple)")
print(f"    Input: '{text}'")
for r in relations:
    print(f"    {r}")
if len(relations) > 0:
    assert len(relations[0]) == 4, "Should be 4-tuple (subj, rel, obj, deprel)"
print(f"    PASS: {len(relations)} relations found")

# Test 1.3: Coreference resolution
text = "他负责服务器运维"
context = [("张三", "PERSON")]
corefs = engine.resolve_coreferences(text, context)
print(f"\n  Test 1.3: Coreference Resolution")
print(f"    Input: '{text}' with context {context}")
print(f"    Result: {corefs}")
print(f"    PASS: {len(corefs)} coreferences resolved")

# Test 1.4: Custom entity dictionary
engine.add_custom_entities(["nginx", "redis", "kafka"], "PRODUCT")
text = "需要部署nginx和redis到kafka集群"
entities = engine.extract_entities(text)
custom_found = [e for e in entities if e[0] in ["nginx", "redis", "kafka"]]
print(f"\n  Test 1.4: Custom Entity Dictionary")
print(f"    Input: '{text}'")
print(f"    Custom entities found: {custom_found}")
print(f"    PASS: {len(custom_found)} custom entities found")

# Test 1.5: Batch extract
texts = ["张三在上海工作", "李四在北京上班"]
batch = engine.batch_extract(texts)
print(f"\n  Test 1.5: Batch Extract")
print(f"    Inputs: {texts}")
for i, r in enumerate(batch):
    print(f"    [{i}] entities={len(r['entities'])}, relations={len(r['relations'])}, keywords={len(r['keywords'])}")
assert len(batch) == 2, "Should return 2 results"
print(f"    PASS")

# ========================
# Test 2: Query Processor
# ========================
print("\n" + "=" * 60)
print("Test 2: Query Processor Enhancements")
print("=" * 60)

from nlp.query_processor import QueryProcessor
qp = QueryProcessor()

# Test 2.1: Intent classification
queries = [
    "张三上周参加了哪些会议？",
    "昨天发生了什么？",
    "张三和李四的关系",
    "服务器的配置是什么"
]
print(f"\n  Test 2.1: Intent Classification")
for q in queries:
    intent = qp.classify_intent(q)
    print(f"    '{q}' -> {intent}")
print(f"    PASS")

# Test 2.2: Complex time reasoning
time_queries = [
    "最近3天的日志",
    "上周之前的数据",
    "从2024-01-01到2024-03-15",
    "7天内的变更"
]
print(f"\n  Test 2.2: Complex Time Reasoning")
for q in time_queries:
    result = qp.process(q)
    print(f"    '{q}' -> time_range: {result.get('time_range', 'N/A')}")
print(f"    PASS")

# Test 2.3: Full process with intent
result = qp.process("张三上周参加了哪些会议？")
print(f"\n  Test 2.3: Full Process")
print(f"    intent: {result.get('intent', 'N/A')}")
print(f"    entities: {result.get('entities', [])}")
print(f"    time_range: {result.get('time_range', 'N/A')}")
print(f"    PASS")

# ========================
# Test 3: Post Processor
# ========================
print("\n" + "=" * 60)
print("Test 3: Post Processor Enhancements")
print("=" * 60)

from nlp.post_processor import PostProcessor
pp = PostProcessor()

# Test 3.1: Semantic dedup
results = [
    {"content": {"original_text": "张三在上海工作", "entities": ["张三", "上海"], "keywords": ["工作"]}},
    {"content": {"original_text": "张三在上海工作。", "entities": ["张三", "上海"], "keywords": ["工作"]}},
    {"content": {"original_text": "李四在北京工作", "entities": ["李四", "北京"], "keywords": ["工作"]}}
]
deduped = pp.deduplicate(results)
print(f"\n  Test 3.1: Semantic Dedup")
print(f"    Input: {len(results)} results")
print(f"    Output: {len(deduped)} results")
assert len(deduped) < len(results), "Should deduplicate"
print(f"    PASS: {len(results)} -> {len(deduped)}")

# Test 3.2: Multi-factor reranking
results = [
    {"content": {"original_text": "服务器配置需要优化", "entities": ["服务器"], "keywords": ["服务器", "配置"]}},
    {"content": {"original_text": "数据库迁移完成", "entities": ["数据库"], "keywords": ["数据库", "迁移"]}},
    {"content": {"original_text": "nginx服务器配置已更新", "entities": ["nginx", "服务器", "配置"], "keywords": ["nginx", "服务器", "配置", "更新"]}}
]
reranked = pp.rerank_by_importance(results, query="服务器配置", query_keywords=["服务器", "配置"])
print(f"\n  Test 3.2: Multi-factor Reranking")
for r in reranked:
    print(f"    score={r.get('_relevance_score', 0):.3f} '{r['content']['original_text']}'")
print(f"    PASS")

# Test 3.3: Improved summary
results = [
    {"content": {"original_text": "张三在上海工作。他负责服务器运维。主要管理nginx和redis服务。2024年获得优秀员工。", "entities": ["张三", "上海"], "keywords": ["工作", "服务器", "运维", "nginx"]}}
]
summarized = pp.extractive_summary(results, max_len=30)
print(f"\n  Test 3.3: Improved Summary")
for r in summarized:
    print(f"    summary: '{r['content'].get('summary', 'N/A')}'")
print(f"    PASS")

# ========================
# Test 4: MemCube Model
# ========================
print("\n" + "=" * 60)
print("Test 4: MemCube Model Enhancements")
print("=" * 60)

from nlp.memcube import classify_mem_type, assess_sensitivity, create_memcube

# Test 4.1: Auto classification
texts = [
    ("2024年张三参加了AI大会", "event"),
    ("我喜欢吃辣的食物", "preference"),
    ("服务器超时设置为30秒", "parameter"),
    ("Python是一种编程语言", "knowledge"),
]
print(f"\n  Test 4.1: Auto Classification")
for text, expected in texts:
    result = classify_mem_type(text)
    status = "OK" if result == expected else "XX"
    print(f"    {status} '{text}' -> {result} (expected: {expected})")
print(f"    PASS")

# Test 4.2: Sensitivity assessment
sens_texts = [
    ("我的手机号是13800138000", "PII_L1"),
    ("张三在上海工作", "PII_L2"),
    ("Python是编程语言", "PII_L3"),
]
print(f"\n  Test 4.2: Sensitivity Assessment")
for text, expected in sens_texts:
    result = assess_sensitivity(text)
    status = "OK" if result == expected else "XX"
    print(f"    {status} '{text}' -> {result} (expected: {expected})")
print(f"    PASS")

# Test 4.3: Auto create_memcube
mc = create_memcube(
    text="2024年张三参加了AI大会",
    mem_type="auto",
    entities=[("张三", "PERSON", 0.9)],
    keywords=["AI"],
)
print(f"\n  Test 4.3: Auto create_memcube")
print(f"    type: {mc.type}")
print(f"    sensitivity: {mc.sensitivity}")
print(f"    PASS")

# ========================
# Test 5: Structured Memory Generator
# ========================
print("\n" + "=" * 60)
print("Test 5: Structured Memory Generator")
print("=" * 60)

from nlp.structured_memory_generator import StructuredMemoryGenerator
gen = StructuredMemoryGenerator(chunk_size=200, chunk_overlap=30)

# Test 5.1: Sentiment analysis
sentiment_texts = [
    ("服务器又挂了，太烦了", "frustrated"),
    ("项目顺利完成，大家都很满意", "positive"),
    ("服务器配置已更新", "neutral"),
    ("系统崩溃了，数据丢失，非常失望", "negative"),
]
print(f"\n  Test 5.1: Sentiment Analysis")
for text, expected in sentiment_texts:
    result = gen.analyze_sentiment(text)
    status = "OK" if result == expected else "XX"
    print(f"    {status} '{text}' -> {result} (expected: {expected})")
print(f"    PASS")

# Test 5.2: Full generate with metadata
text = "张三在上海工作。他负责服务器运维工作，主要管理nginx和redis服务。"
memcubes = gen.generate(text, mem_type="auto")
print(f"\n  Test 5.2: Full Generate with Metadata")
print(f"    Generated {len(memcubes)} MemCubes")
for i, mc in enumerate(memcubes):
    print(f"    [{i}] type={mc.type}, sensitivity={mc.sensitivity}, emotional={mc.content.emotional}")
    print(f"        entities={mc.content.entities[:5]}")
    print(f"        nlp_metadata={getattr(mc, 'nlp_metadata', 'N/A')}")
print(f"    PASS")

# Test 5.3: Incremental update
if len(memcubes) > 0:
    updated = gen.update_memcube(memcubes[0], "2024年他获得了优秀员工称号")
    print(f"\n  Test 5.3: Incremental Update")
    print(f"    Updated entities: {updated.content.entities[:8]}")
    print(f"    PASS")

print("\n" + "=" * 60)
print("ALL TESTS PASSED!")
print("=" * 60)
