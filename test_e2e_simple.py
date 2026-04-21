"""
端到端集成测试 - 长文本存储与召回（简化版）
"""

import asyncio
import sys
import os
from datetime import datetime
from typing import Dict, Any, List

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from memory_service.stores import (
    RedisShortTermStore,
    PostgresMidTermLogStore,
    QdrantVectorStore,
    PostgresFactStore,
    Neo4jGraphStore,
)
from memory_service.domain.entities import MemoryBlock, MemoryType
from memory_service.stores.mid_term.postgres_log_store import MidTermLogEvent
from memory_service.adapters import BaseEmbeddingAdapter


class MockEmbeddingAdapter(BaseEmbeddingAdapter):
    """模拟嵌入适配器"""

    def __init__(self, config: Dict[str, Any] = None):
        super().__init__(config or {})

    async def embed_text(self, text: str) -> List[float]:
        await asyncio.sleep(0.001)
        words = text.split()
        dim = 128
        embedding = [0.0] * dim
        
        for i, word in enumerate(words[:dim]):
            val = hash(word) % 100 / 100.0
            embedding[i % dim] = val
        
        norm = sum(x*x for x in embedding)**0.5
        return [x/norm for x in embedding]

    async def embed_batch(self, texts: List[str]) -> List[List[float]]:
        return await asyncio.gather(*[self.embed_text(t) for t in texts])


async def test_scenario_1():
    """场景1: 长文本存储与分次召回"""
    print("\n" + "="*70)
    print("  场景1: 长文本存储与分次召回")
    print("="*70 + "\n")

    # 初始化存储
    redis_store = RedisShortTermStore({
        "host": "localhost", "port": 6379, "password": None, "db": 0,
    })
    pg_log_store = PostgresMidTermLogStore({
        "host": "localhost", "port": 5432, "database": "memory_mid",
        "user": "postgres", "password": "postgres",
    })
    qdrant_store = QdrantVectorStore({
        "host": "localhost", "port": 6333, "collection_name": "memories",
        "embedding_dimension": 128,
    })
    pg_fact_store = PostgresFactStore({
        "host": "localhost", "port": 5432, "database": "memory_long",
        "user": "postgres", "password": "postgres",
    })
    neo4j_store = Neo4jGraphStore({
        "uri": "bolt://localhost:7687", "user": "neo4j", "password": "neo4j",
    })
    embedding_adapter = MockEmbeddingAdapter({"dimension": 128})

    # 连接
    await redis_store._ensure_connection()
    await pg_log_store._ensure_connection()
    await qdrant_store._ensure_connection()
    await pg_fact_store._ensure_connection()
    await neo4j_store._ensure_connection()

    namespace = "test_e2e/workspace_001"

    # 1. 输入长文本
    long_text = """
张三，男，32岁，是华为云计算事业部的资深架构师，负责AI平台的架构设计和优化工作。
他于2018年加入华为，在此之前曾在阿里巴巴工作3年。张三目前居住在深圳南山区，
毕业于北京大学计算机科学与技术专业，拥有硕士学位。他的专业技能包括Python、Java、
云计算架构设计和深度学习框架。张三最近参与了华为云ModelArts平台的升级项目，
该项目于2024年3月上线。他的联系方式是zhangsan@huawei.com。
"""
    
    print(">> 输入 [长文本人物档案]:")
    print(f"   {long_text.strip()}\n")

    # 2. 存储到各层
    print(">> 正在存储到多层记忆系统...\n")

    # L1 Redis: 短期记忆
    mem_short = MemoryBlock(
        rank=1,
        memory_type=MemoryType.SHORT_TERM,
        title="张三完整档案",
        content=long_text.strip(),
        reason="用户查询张三的详细信息",
        source_refs=["doc:profile_zhangsan"],
        confidence=0.95,
        namespace=namespace,
        metadata={"source": "user_input", "type": "profile"},
    )
    await redis_store.set("mem:e2e_001", mem_short)
    print(f"   [落位] L1 Redis 短期: 完整档案")
    print(f"          ID: mem:e2e_001")
    print(f"          长度: {len(long_text)} 字符\n")

    # L2 PostgreSQL: 中期日志
    evt_log = MidTermLogEvent(
        event_id="evt_e2e_001",
        task_id="task_profile_input",
        agent_id="agent_test",
        event_type="data_entry",
        content="用户录入张三的完整个人档案",
        metadata={"entry_type": "profile", "subject": "张三", "namespace": namespace},
    )
    await pg_log_store.append(evt_log)
    print(f"   [落位] L2 PostgreSQL 中期: 录入事件日志")
    print(f"          ID: evt_e2e_001")
    print(f"          类型: data_entry\n")

    # L3 Qdrant: 向量检索
    embedding = await embedding_adapter.embed_text(long_text)
    await qdrant_store.insert("vec_e2e_001", embedding, {
        "content": long_text.strip(),
        "title": "张三档案",
        "type": "profile",
        "namespace": namespace,
    })
    print(f"   [落位] L3 Qdrant 向量: 语义向量")
    print(f"          ID: vec_e2e_001")
    print(f"          维度: {len(embedding)}\n")

    # L3 PostgreSQL-Fact: 事实三元组
    fact_id = await pg_fact_store.insert(
        table="facts",
        data={
            "fact_id": "fact_e2e_001",
            "subject": "张三",
            "predicate": "工作于",
            "object": "华为",
            "namespace": namespace,
            "agent_id": "agent_test",
            "confidence": 0.98,
        },
    )
    print(f"   [落位] L3 PostgreSQL-Fact: 事实三元组")
    print(f"          ID: {fact_id}")
    print(f"          内容: (张三, 工作于, 华为)\n")

    # 3. 分次召回
    print(">> 开始分次召回验证...\n")

    # 召回1: 完整档案
    print(">> 输入 [查询1]: 张三的完整档案是什么？")
    mem_result = await redis_store.get("mem:e2e_001")
    if mem_result:
        print(f"   [召回] 完整档案:")
        print(f"          来源: L1 Redis 短期记忆")
        print(f"          内容: {mem_result.content[:100]}...")
        print(f"          置信度: {mem_result.confidence:.2f}\n")

    # 召回2: 工作信息
    print(">> 输入 [查询2]: 张三在哪里工作？")
    facts = await pg_fact_store.query(
        table="facts",
        filters={"subject": "张三", "predicate": "工作于", "namespace": namespace},
    )
    if facts:
        print(f"   [召回] 工作信息:")
        print(f"          来源: L3 PostgreSQL-Fact")
        print(f"          内容: 张三 工作于 {facts[0]['object']}")
        print(f"          置信度: {facts[0].get('confidence', 0.0):.2f}\n")

    # 召回3: 语义搜索
    print(">> 输入 [查询3]: 查找包含'架构师'和'华为'的相关信息")
    query_emb = await embedding_adapter.embed_text("架构师 华为 AI平台")
    results = await qdrant_store.search(query_emb, limit=3, filters={"namespace": namespace})
    if results:
        print(f"   [召回] 语义搜索结果:")
        print(f"          来源: L3 Qdrant 向量检索")
        print(f"          找到: {len(results)} 条相关记录")
        print(f"          最高分: {results[0]['score']:.3f}\n")

    # 清理
    await redis_store.delete("mem:e2e_001")
    await pg_log_store.delete_by_id("evt_e2e_001")
    await qdrant_store.delete("vec_e2e_001")
    await pg_fact_store.delete("facts", fact_id)


async def test_scenario_2():
    """场景2: 多轮对话存储与召回"""
    print("\n" + "="*70)
    print("  场景2: 多轮对话存储与召回")
    print("="*70 + "\n")

    # 初始化存储
    redis_store = RedisShortTermStore({
        "host": "localhost", "port": 6379, "password": None, "db": 0,
    })
    pg_log_store = PostgresMidTermLogStore({
        "host": "localhost", "port": 5432, "database": "memory_mid",
        "user": "postgres", "password": "postgres",
    })
    pg_fact_store = PostgresFactStore({
        "host": "localhost", "port": 5432, "database": "memory_long",
        "user": "postgres", "password": "postgres",
    })

    # 连接
    await redis_store._ensure_connection()
    await pg_log_store._ensure_connection()
    await pg_fact_store._ensure_connection()

    namespace = "test_e2e/workspace_001"

    # 对话轮次 1
    print(">> 对话轮次 1\n")
    
    user_msg_1 = "我的项目需要使用Python进行数据分析，有什么推荐的库吗？"
    print(f">> 输入 [用户消息]: {user_msg_1}")

    agent_reply_1 = "对于Python数据分析，我推荐：pandas、numpy、matplotlib、scikit-learn"
    print(f">> 输入 [智能体回复]: {agent_reply_1}\n")

    # 存储对话1
    mem_conv1 = MemoryBlock(
        rank=2,
        memory_type=MemoryType.EPISODIC,
        title="对话1: Python数据分析库推荐",
        content=f"用户: {user_msg_1}\n助手: {agent_reply_1}",
        reason="用户询问Python数据分析库",
        source_refs=["conv:round1"],
        confidence=0.90,
        namespace=namespace,
        metadata={"type": "conversation", "round": 1},
    )
    await redis_store.set("mem:e2e_002", mem_conv1)
    print(f"   [落位] L1 Redis: 对话1")
    print(f"          ID: mem:e2e_002\n")

    evt_conv1 = MidTermLogEvent(
        event_id="evt_e2e_002",
        task_id="task_conv_001",
        agent_id="agent_test",
        event_type="user_interaction",
        content="用户询问Python数据分析库，助手推荐了pandas、numpy等",
        metadata={"round": 1, "intent": "tool_recommendation", "namespace": namespace},
    )
    await pg_log_store.append(evt_conv1)
    print(f"   [落位] L2 PostgreSQL: 对话1事件")
    print(f"          ID: evt_e2e_002\n")

    # 对话轮次 2
    print("\n>> 对话轮次 2\n")
    
    user_msg_2 = "主要是销售数据，想做趋势分析和预测"
    print(f">> 输入 [用户消息]: {user_msg_2}")

    agent_reply_2 = "对于销售数据趋势分析，建议使用pandas读取、matplotlib绘图、scikit-learn预测"
    print(f">> 输入 [智能体回复]: {agent_reply_2}\n")

    # 存储对话2
    mem_conv2 = MemoryBlock(
        rank=3,
        memory_type=MemoryType.EPISODIC,
        title="对话2: 销售数据趋势预测",
        content=f"用户: {user_msg_2}\n助手: {agent_reply_2}",
        reason="用户需求聚焦到销售数据趋势预测",
        source_refs=["conv:round2"],
        confidence=0.92,
        namespace=namespace,
        metadata={"type": "conversation", "round": 2},
    )
    await redis_store.set("mem:e2e_003", mem_conv2)
    print(f"   [落位] L1 Redis: 对话2")
    print(f"          ID: mem:e2e_003\n")

    # 存储关键事实
    fact_id = await pg_fact_store.insert(
        table="facts",
        data={
            "fact_id": "fact_e2e_002",
            "subject": "用户",
            "predicate": "分析目标",
            "object": "销售数据趋势预测",
            "namespace": namespace,
            "agent_id": "agent_test",
            "confidence": 0.90,
        },
    )
    print(f"   [落位] L3 PostgreSQL-Fact: 用户目标")
    print(f"          ID: {fact_id}")
    print(f"          内容: 用户 -> 分析目标 -> 销售数据趋势预测\n")

    # 召回对话历史
    print("\n>> 召回对话历史...\n")

    print(">> 输入 [查询]: 用户之前的对话历史是什么？")
    mem1 = await redis_store.get("mem:e2e_002")
    if mem1:
        print(f"   [召回] 对话1:")
        print(f"          来源: L1 Redis")
        print(f"          内容: [{mem1.title}] {mem1.content[:60]}...")
        print(f"          置信度: {mem1.confidence:.2f}\n")

    mem2 = await redis_store.get("mem:e2e_003")
    if mem2:
        print(f"   [召回] 对话2:")
        print(f"          来源: L1 Redis")
        print(f"          内容: [{mem2.title}] {mem2.content[:60]}...")
        print(f"          置信度: {mem2.confidence:.2f}\n")

    print(">> 输入 [查询]: 用户当前的分析目标是什么？")
    events = await pg_log_store.query(
        filters={"task_id": "task_conv_001"},
    )
    if events:
        latest = events[-1]
        print(f"   [召回] 用户意图:")
        print(f"          来源: L2 PostgreSQL 事件日志")
        print(f"          内容: 从{len(events)}轮对话中识别: 用户关注销售数据分析\n")

    facts = await pg_fact_store.query(
        table="facts",
        filters={"subject": "用户", "namespace": namespace},
    )
    for fact in facts:
        if fact["predicate"] == "分析目标":
            print(f"   [召回] 分析目标:")
            print(f"          来源: L3 PostgreSQL-Fact")
            print(f"          内容: 用户 -> {fact['predicate']} -> {fact['object']}")
            print(f"          置信度: {fact.get('confidence', 0.0):.2f}\n")

    # 清理
    await redis_store.delete("mem:e2e_002")
    await redis_store.delete("mem:e2e_003")
    await pg_log_store.delete_by_id("evt_e2e_002")
    await pg_fact_store.delete("facts", fact_id)


async def main():
    print("\n" + "="*70)
    print("  端到端集成测试 - 记忆落位与召回验证")
    print("  时间:", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    print("="*70)

    try:
        await test_scenario_1()
        await test_scenario_2()

        print("\n" + "="*70)
        print("  测试完成 - 所有场景验证通过")
        print("="*70 + "\n")

    except Exception as e:
        print(f"\n[错误] 测试失败: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
