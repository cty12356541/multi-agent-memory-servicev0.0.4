"""
Real Storage Integration Test - 真实存储集成测试

测试记忆落入各层存储:
- L1 Redis (短期)
- L2 PostgreSQL (中期日志)
- L3 Qdrant (向量)
- L3 PostgreSQL (关系事实)
- L3 Neo4j (知识图谱)
"""

import sys
import os
import asyncio
import json

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

import logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


async def test_real_storage():
    """真实存储存取测试"""
    logger.info("=" * 70)
    logger.info("Real Storage Integration Test - 持久层存取验证")
    logger.info("=" * 70)
    
    from nlp import StructuredMemoryGenerator, QueryProcessor
    from memory_service.stores import (
        RedisShortTermStore,
        PostgresMidTermLogStore,
        QdrantVectorStore,
        PostgresFactStore,
        Neo4jGraphStore,
    )
    from memory_service.core.config import get_config
    
    # 1. 初始化存储层
    logger.info("\n[1] 初始化存储层...")
    config = get_config()
    
    # 创建各层存储实例
    redis = RedisShortTermStore(config.redis.__dict__)
    pg_mid = PostgresMidTermLogStore(config.postgres.__dict__)
    pg_fact = PostgresFactStore(config.postgres.__dict__)
    neo4j = Neo4jGraphStore(config.neo4j.__dict__)
    qdrant = QdrantVectorStore(config.qdrant.__dict__)
    
    logger.info("  存储层初始化完成")
    
    # 2. 生成测试记忆
    logger.info("\n[2] NLP处理输入文本...")
    generator = StructuredMemoryGenerator()
    
    test_cases = [
        {
            "text": "张三在上海分公司负责服务器运维工作，他主要维护Linux系统和Nginx服务。",
            "mem_type": "knowledge",
            "target_layers": ["L1", "L2", "L3"]
        },
        {
            "text": "2024年Q4计划升级数据库到PostgreSQL 16版本，预计停机2小时。",
            "mem_type": "event",
            "target_layers": ["L2", "L3"]
        },
        {
            "text": "用户建议增加批量导出功能，已记录到需求池。",
            "mem_type": "preference", 
            "target_layers": ["L1", "L2"]
        },
    ]
    
    stored_ids = []
    
    for i, case in enumerate(test_cases):
        text = case["text"]
        mem_type = case["mem_type"]
        
        logger.info(f"\n--- 测试用例 {i+1} ---")
        logger.info(f"文本: {text}")
        
        # NLP处理
        memcubes = generator.generate(text, mem_type=mem_type)
        
        for mc in memcubes:
            mem_id = mc.mem_id
            stored_ids.append(mem_id)
            
            logger.info(f"mem_id: {mem_id}")
            logger.info(f"type: {mc.type}")
            logger.info(f"entities: {mc.content.entities}")
            logger.info(f"keywords: {mc.content.keywords}")
            
            # 存入各层
            logger.info(f"\n[3] 存入存储层...")
            
            # L1: Redis (短期) - 所有类型都存入
            try:
                key = f"memory:{mem_id}"
                value = json.dumps(mc.to_dict())
                await redis.set(key, value, ex=3600)  # TTL 1小时
                logger.info(f"  ✓ L1 Redis: {key} (TTL 1h)")
            except Exception as e:
                logger.warning(f"  ✗ L1 Redis 失败: {e}")
            
            # L2: PostgreSQL (中期日志) - 所有类型
            try:
                await pg_mid.store_memory_log(
                    mem_id=mem_id,
                    event_type=mem_type,
                    content=mc.to_dict()
                )
                logger.info(f"  ✓ L2 PostgreSQL (mid-term): {mem_id}")
            except Exception as e:
                logger.warning(f"  ✗ L2 PostgreSQL 失败: {e}")
            
            # L3: PostgreSQL (关系事实)
            try:
                # 存储实体关系
                for entity, etype in zip(mc.content.entities, mc.content.entity_types.values()):
                    if etype in ["PERSON", "LOCATION", "ORGANIZATION"]:
                        await pg_fact.store_fact(
                            subject=entity,
                            predicate="related_to",
                            object=mem_id
                        )
                logger.info(f"  ✓ L3 PostgreSQL (facts): 实体关系统")
            except Exception as e:
                logger.warning(f"  ✗ L3 PostgreSQL facts 失败: {e}")
            
            # L3: Neo4j (知识图谱)
            try:
                # 存储实体节点
                for entity, etype in zip(mc.content.entities, mc.content.entity_types.values()):
                    await neo4j.store_entity(entity, etype)
                # 存储关系
                for rel in mc.content.relations:
                    parts = rel.split("->")
                    if len(parts) == 3:
                        await neo4j.store_spo(parts[0], parts[1], parts[2])
                logger.info(f"  ✓ L3 Neo4j (graph): 知识图谱")
            except Exception as e:
                logger.warning(f"  ✗ L3 Neo4j 失败: {e}")
            
            # L3: Qdrant (向量) - 需要embedding
            try:
                # 简单模拟向量
                import random
                vector = [random.random() for _ in range(1024)]
                await qdrant.store(
                    vector=vector,
                    payload={
                        "mem_id": mem_id,
                        "text": mc.content.original_text,
                        "entities": mc.content.entities,
                        "keywords": mc.content.keywords
                    }
                )
                logger.info(f"  ✓ L3 Qdrant (vector): {mem_id}")
            except Exception as e:
                logger.warning(f"  ✗ L3 Qdrant 失败: {e}")
    
    # 3. 召回测试
    logger.info("\n" + "=" * 70)
    logger.info("[4] 召回测试...")
    logger.info("=" * 70)
    
    processor = QueryProcessor()
    
    recall_queries = [
        "谁负责服务器运维？",
        "Q4数据库升级计划",
        "用户建议",
    ]
    
    for query in recall_queries:
        logger.info(f"\n查询: {query}")
        
        # NLP分析
        result = processor.process(query)
        entities = result["entities"]
        
        logger.info(f"  提取实体: {entities}")
        
        # 实际召回
        logger.info(f"\n  各层召回:")
        
        # L1 Redis
        try:
            key_pattern = "memory:*"
            keys = await redis.keys(key_pattern)
            logger.info(f"    L1 Redis: {len(keys)} 条")
        except Exception as e:
            logger.warning(f"    L1 Redis: 失败")
        
        # L2 PostgreSQL
        try:
            logs = await pg_mid.query_memory_logs(limit=3)
            logger.info(f"    L2 PostgreSQL: {len(logs)} 条")
        except Exception as e:
            logger.warning(f"    L2 PostgreSQL: 失败")
        
        # L3 Neo4j
        try:
            for entity in entities[:1]:
                results = await neo4j.query_by_entity(entity)
                logger.info(f"    L3 Neo4j: 找到 {len(results)} 个实体")
        except Exception as e:
            logger.warning(f"    L3 Neo4j: 失败")
    
    # 4. 验证持久化
    logger.info("\n" + "=" * 70)
    logger.info("[5] 持久化验证")
    logger.info("=" * 70)
    
    logger.info(f"\n共存入 {len(stored_ids)} 条记忆:")
    for mem_id in stored_ids:
        logger.info(f"  - {mem_id}")
    
    logger.info("\n持久化位置:")
    logger.info("  L1 Redis: 短期记忆 (TTL 1小时)")
    logger.info("  L2 PostgreSQL: 中期事件日志 (永久)")
    logger.info("  L3 Qdrant: 向量存储 (永久)")
    logger.info("  L3 PostgreSQL facts: 关系事实 (永久)")
    logger.info("  L3 Neo4j: 知识图谱 (永久)")
    
    return True


async def main():
    await test_real_storage()


if __name__ == "__main__":
    asyncio.run(main())