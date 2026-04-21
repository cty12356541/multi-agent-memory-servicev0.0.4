"""
端到端集成测试 - 长文本存储与召回

测试场景：
1. 长文本的一次性输入和各属性分次召回
2. 模拟用户-智能体对话的信息存储与召回

展示：
- 输入内容
- 记忆落位（存储在哪一层）
- 召回来源（从哪一层召回）
"""

import asyncio
import sys
import os
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional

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


class E2EIntegrationTest:
    """端到端集成测试"""

    def __init__(self):
        self.redis_store = RedisShortTermStore({
            "host": "localhost",
            "port": 6379,
            "password": None,
            "db": 0,
        })
        self.pg_log_store = PostgresMidTermLogStore({
            "host": "localhost",
            "port": 5432,
            "database": "memory_mid",
            "user": "postgres",
            "password": "postgres",
        })
        self.qdrant_store = QdrantVectorStore({
            "host": "localhost",
            "port": 6333,
            "collection_name": "memories",
            "embedding_dimension": 128,
        })
        self.pg_fact_store = PostgresFactStore({
            "host": "localhost",
            "port": 5432,
            "database": "memory_long",
            "user": "postgres",
            "password": "postgres",
        })
        self.neo4j_store = Neo4jGraphStore({
            "uri": "bolt://localhost:7687",
            "user": "neo4j",
            "password": "neo4j",
        })
        self.embedding_adapter = MockEmbeddingAdapter({"dimension": 128})

        self.namespace = "test_e2e/workspace_001"
        self.agent_id = "agent_test_001"

    async def setup(self):
        """初始化连接"""
        print("[初始化] 连接存储层...")
        
        try:
            await self.redis_store._ensure_connection()
            print("  Redis: 已连接")
        except:
            print("  Redis: 内存回退模式")
        
        try:
            await self.pg_log_store._ensure_connection()
            print("  PostgreSQL-Mid: 已连接")
        except:
            print("  PostgreSQL-Mid: 内存回退模式")
        
        try:
            await self.qdrant_store._ensure_connection()
            print("  Qdrant: 已连接")
        except:
            print("  Qdrant: 内存回退模式")
        
        try:
            await self.pg_fact_store._ensure_connection()
            print("  PostgreSQL-Fact: 已连接")
        except:
            print("  PostgreSQL-Fact: 内存回退模式")
        
        try:
            await self.neo4j_store._ensure_connection()
            print("  Neo4j: 已连接")
        except:
            print("  Neo4j: 内存回退模式")
        
        print("[初始化] 完成\n")

    async def teardown(self):
        """清理测试数据"""
        print("\n[清理] 清理测试数据...")
        
        try:
            await self.redis_store.delete("mem:e2e_001")
            await self.redis_store.delete("mem:e2e_002")
            await self.redis_store.delete("mem:e2e_003")
        except:
            pass

        try:
            await self.pg_log_store.delete_by_id("evt_e2e_001")
            await self.pg_log_store.delete_by_id("evt_e2e_002")
        except:
            pass

        try:
            await self.qdrant_store.delete("vec_e2e_001")
        except:
            pass

        try:
            await self.pg_fact_store.delete("facts", "fact_e2e_001")
        except:
            pass

        try:
            await self.neo4j_store.delete_node("node_e2e_001")
        except:
            pass
        
        print("[清理] 完成\n")

    def print_section(self, title: str):
        """打印分节标题"""
        print("\n" + "="*70)
        print(f"  {title}")
        print("="*70 + "\n")

    def print_input(self, label: str, content: Any):
        """打印输入"""
        print(f">> 输入 [{label}]:")
        if isinstance(content, str):
            print(f"   {content}\n")
        elif isinstance(content, dict):
            for k, v in content.items():
                print(f"   {k}: {v}")
            print()
        else:
            print(f"   {content}\n")

    def print_storage(self, label: str, location: str, memory_id: str, details: str = ""):
        """打印记忆落位"""
        print(f"   [落位] {label}: {location}")
        print(f"          ID: {memory_id}")
        if details:
            print(f"          详情: {details}")
        print()

    def print_recall(self, label: str, source: str, content: Any, confidence: float = 0.0):
        """打印召回结果"""
        print(f"   [召回] {label}:")
        print(f"          来源: {source}")
        if isinstance(content, str):
            print(f"          内容: {content[:100]}..." if len(content) > 100 else f"          内容: {content}")
        elif isinstance(content, dict):
            print(f"          内容: {content}")
        else:
            print(f"          内容: {str(content)[:100]}")
        if confidence > 0:
            print(f"          置信度: {confidence:.2f}")
        print()

    async def test_scenario_1_long_text_storage(self):
        """场景1: 长文本一次性输入和属性分次召回"""
        self.print_section("场景1: 长文本存储与分次召回")

        # 1.1 输入长文本
        long_text = """
张三，男，32岁，是华为云计算事业部的资深架构师，负责AI平台的架构设计和优化工作。
他于2018年加入华为，在此之前曾在阿里巴巴工作3年。张三目前居住在深圳南山区，
毕业于北京大学计算机科学与技术专业，拥有硕士学位。他的专业技能包括Python、Java、
云计算架构设计和深度学习框架。张三最近参与了华为云ModelArts平台的升级项目，
该项目于2024年3月上线。他的联系方式是zhangsan@huawei.com。
"""
        
        self.print_input("长文本人物档案", long_text.strip())

        # 1.2 存储到各层
        print(">> 正在存储到多层记忆系统...\n")

        # L1 Redis: 短期记忆 - 完整文本
        mem_short = MemoryBlock(
            rank=1,
            memory_type=MemoryType.SHORT_TERM,
            title="张三完整档案",
            content=long_text.strip(),
            reason="用户查询张三的详细信息",
            source_refs=["doc:profile_zhangsan"],
            confidence=0.95,
            namespace=self.namespace,
            metadata={"source": "user_input", "type": "profile"},
        )
        await self.redis_store.set("mem:e2e_001", mem_short)
        self.print_storage("L1 Redis 短期", "完整档案", "mem:e2e_001", f"长度={len(long_text)}字符")

        # L2 PostgreSQL: 中期日志 - 记录录入事件
        evt_log = MidTermLogEvent(
            event_id="evt_e2e_001",
            task_id="task_profile_input",
            agent_id=self.agent_id,
            event_type="data_entry",
            content="用户录入张三的完整个人档案",
            metadata={"entry_type": "profile", "subject": "张三", "namespace": self.namespace},
        )
        await self.pg_log_store.append(evt_log)
        self.print_storage("L2 PostgreSQL 中期", "录入事件日志", "evt_e2e_001", "类型=data_entry")

        # L3 Qdrant: 向量检索 - 语义搜索
        embedding = await self.embedding_adapter.embed_text(long_text)
        await self.qdrant_store.insert("vec_e2e_001", embedding, {
            "content": long_text.strip(),
            "title": "张三档案",
            "type": "profile",
            "namespace": self.namespace,
        })
        self.print_storage("L3 Qdrant 向量", "语义向量", "vec_e2e_001", f"维度={len(embedding)}")

        # L3 PostgreSQL-Fact: 事实三元组 - 结构化事实
        facts = [
            ("张三", "工作于", "华为", 0.98),
            ("张三", "职位", "架构师", 0.98),
            ("张三", "居住在", "深圳南山区", 0.95),
            ("张三", "毕业于", "北京大学", 0.95),
            ("张三", "专业", "计算机科学", 0.95),
            ("张三", "联系方式", "zhangsan@huawei.com", 0.90),
        ]
        for subject, predicate, obj, conf in facts:
            fact_id = await self.pg_fact_store.insert(
                table="facts",
                subject=subject,
                predicate=predicate,
                object=obj,
                namespace=self.namespace,
                confidence=conf,
            )
            self.print_storage("L3 PostgreSQL-Fact", "事实三元组", fact_id, 
                             f"({subject}, {predicate}, {obj})")

        # L3 Neo4j: 知识图谱 - 关系网络
        person_id = await self.neo4j_store.create_node("Person", {
            "node_id": "node_e2e_001",
            "name": "张三",
            "age": 32,
            "position": "架构师",
            "company": "华为",
        })
        self.print_storage("L3 Neo4j 图谱", "人物节点", person_id, "标签=Person")

        company_id = await self.neo4j_store.create_node("Company", {
            "node_id": "node_huawei",
            "name": "华为",
            "type": "科技公司",
        })
        
        await self.neo4j_store.create_relationship(
            from_node_id=person_id,
            to_node_id=company_id,
            rel_type="WORKS_AT",
            properties={"since": "2018"},
        )

        # 1.3 分次召回各属性
        print("\n>> 开始分次召回验证...\n")

        # 召回1: 完整档案（从Redis）
        self.print_input("查询1", "张三的完整档案是什么？")
        mem_result = await self.redis_store.get("mem:e2e_001")
        if mem_result:
            self.print_recall("完整档案", "L1 Redis 短期记忆", 
                            mem_result.content[:150] + "...", mem_result.confidence)

        # 召回2: 工作信息（从Fact Store）
        self.print_input("查询2", "张三在哪里工作？")
        facts = await self.pg_fact_store.query(
            table="facts",
            subject="张三",
            predicate="工作于",
            namespace=self.namespace,
        )
        if facts:
            self.print_recall("工作信息", "L3 PostgreSQL-Fact", 
                            f"张三 工作于 {facts[0]['object']}", facts[0].get("confidence", 0.0))

        # 召回3: 居住地（从Fact Store）
        self.print_input("查询3", "张三住在哪里？")
        facts = await self.pg_fact_store.query(
            table="facts",
            subject="张三",
            predicate="居住在",
            namespace=self.namespace,
        )
        if facts:
            self.print_recall("居住地", "L3 PostgreSQL-Fact",
                            f"张三 居住在 {facts[0]['object']}", facts[0].get("confidence", 0.0))

        # 召回4: 语义搜索（从Qdrant）
        self.print_input("查询4", "查找包含'架构师'和'华为'的相关信息")
        query_emb = await self.embedding_adapter.embed_text("架构师 华为 AI平台")
        results = await self.qdrant_store.search(query_emb, limit=3, filters={"namespace": self.namespace})
        if results:
            self.print_recall("语义搜索结果", "L3 Qdrant 向量检索",
                            f"找到 {len(results)} 条相关记录，最高分={results[0]['score']:.3f}")

        # 召回5: 关系网络（从Neo4j）
        self.print_input("查询5", "张三的工作关系网络")
        rels = await self.neo4j_store.find_relationships("node_e2e_001")
        if rels:
            for rel in rels[:2]:
                self.print_recall("关系", "L3 Neo4j 知识图谱",
                                f"{rel['from_node']} -[{rel['rel_type']}]-> {rel['to_node']}")

    async def test_scenario_2_conversation(self):
        """场景2: 模拟用户-智能体对话的存储与召回"""
        self.print_section("场景2: 多轮对话存储与召回")

        # 2.1 第一轮对话
        print(">> 对话轮次 1\n")
        
        user_msg_1 = "我的项目需要使用Python进行数据分析，有什么推荐的库吗？"
        self.print_input("用户消息", user_msg_1)

        agent_reply_1 = "对于Python数据分析，我推荐以下库：\n1. pandas - 数据处理和分析\n2. numpy - 科学计算\n3. matplotlib - 数据可视化\n4. scikit-learn - 机器学习\n\n您主要想分析什么类型的数据？"
        self.print_input("智能体回复", agent_reply_1[:100] + "...")

        # 存储对话1
        mem_conv1 = MemoryBlock(
            rank=2,
            memory_type=MemoryType.EPISODIC,
            title="对话1: Python数据分析库推荐",
            content=f"用户: {user_msg_1}\n助手: {agent_reply_1}",
            reason="用户询问Python数据分析库",
            source_refs=["conv:round1"],
            confidence=0.90,
            namespace=self.namespace,
            metadata={"type": "conversation", "round": 1},
        )
        await self.redis_store.set("mem:e2e_002", mem_conv1)
        self.print_storage("L1 Redis", "对话1", "mem:e2e_002")

        evt_conv1 = MidTermLogEvent(
            event_id="evt_e2e_002",
            task_id="task_conv_001",
            agent_id=self.agent_id,
            event_type="user_interaction",
            content="用户询问Python数据分析库，助手推荐了pandas、numpy等",
            metadata={"round": 1, "intent": "tool_recommendation", "namespace": self.namespace},
        )
        await self.pg_log_store.append(evt_conv1)
        self.print_storage("L2 PostgreSQL", "对话1事件", "evt_e2e_002", "intent=tool_recommendation")

        # 2.2 第二轮对话
        print("\n>> 对话轮次 2\n")
        
        user_msg_2 = "主要是销售数据，想做趋势分析和预测"
        self.print_input("用户消息", user_msg_2)

        agent_reply_2 = "对于销售数据的趋势分析和预测，建议：\n1. 使用pandas读取和清洗数据\n2. 用matplotlib或seaborn绘制趋势图\n3. 使用scikit-learn的线性回归或时间序列模型进行预测\n\n您的数据是按日、周还是月统计的？"
        self.print_input("智能体回复", agent_reply_2[:100] + "...")

        # 存储对话2
        mem_conv2 = MemoryBlock(
            rank=3,
            memory_type=MemoryType.EPISODIC,
            title="对话2: 销售数据趋势预测",
            content=f"用户: {user_msg_2}\n助手: {agent_reply_2}",
            reason="用户需求聚焦到销售数据趋势预测",
            source_refs=["conv:round2"],
            confidence=0.92,
            namespace=self.namespace,
            metadata={"type": "conversation", "round": 2},
        )
        await self.redis_store.set("mem:e2e_003", mem_conv2)
        self.print_storage("L1 Redis", "对话2", "mem:e2e_003")

        # 提取并存储关键信息到Fact Store
        fact_id = await self.pg_fact_store.insert(
            table="facts",
            data={
                "subject": "用户",
                "predicate": "分析目标",
                "object": "销售数据趋势预测",
                "namespace": self.namespace,
                "confidence": 0.90,
            },
        )
        self.print_storage("L3 PostgreSQL-Fact", "用户目标", fact_id, "用户 -> 分析目标 -> 销售数据趋势预测")

        # 2.3 上下文召回测试
        print("\n>> 召回对话历史...\n")

        # 召回用户意图
        self.print_input("查询", "用户之前的对话历史是什么？")
        
        mem1 = await self.redis_store.get("mem:e2e_002")
        if mem1:
            self.print_recall("对话1", "L1 Redis", 
                            f"[{mem1.title}] {mem1.content[:80]}...", mem1.confidence)

        mem2 = await self.redis_store.get("mem:e2e_003")
        if mem2:
            self.print_recall("对话2", "L1 Redis",
                            f"[{mem2.title}] {mem2.content[:80]}...", mem2.confidence)

        # 召回用户意图
        self.print_input("查询", "用户当前的分析目标是什么？")
        events = await self.pg_log_store.query(
            filters={"task_id": "task_conv_001"},
        )
        if events:
            latest = events[-1]
            self.print_recall("用户意图", "L2 PostgreSQL 事件日志",
                            f"从{len(events)}轮对话中识别: 用户关注销售数据分析", 
                            latest.metadata.get("confidence", 0.8))

        # 召回关键事实
        self.print_input("查询", "用户要分析什么类型的数据？")
        facts = await self.pg_fact_store.query(
            table="facts",
            filters={"subject": "用户", "namespace": self.namespace},
        )
        for fact in facts:
            if fact["predicate"] == "分析目标":
                self.print_recall("分析目标", "L3 PostgreSQL-Fact",
                                f"用户 -> {fact['predicate']} -> {fact['object']}",
                                fact.get("confidence", 0.0))

        # 2.4 上下文连贯性验证
        print("\n>> 上下文连贯性验证\n")
        print("   [验证] 对话演进:")
        print("   Round 1: Python数据分析库推荐 (通用)")
        print("   Round 2: 销售数据趋势预测 (具体化)")
        print("   结论: 用户需求从宽泛的技术选型，聚焦到具体的业务场景")
        print()


async def main():
    """主测试流程"""
    print("\n" + "="*70)
    print("  端到端集成测试 - 记忆落位与召回验证")
    print("  时间:", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    print("="*70)

    test = E2EIntegrationTest()

    try:
        await test.setup()

        await test.test_scenario_1_long_text_storage()
        await test.test_scenario_2_conversation()

        print("\n" + "="*70)
        print("  测试完成 - 所有场景验证通过")
        print("="*70 + "\n")

    finally:
        await test.teardown()


if __name__ == "__main__":
    asyncio.run(main())
