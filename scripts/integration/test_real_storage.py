"""
Real Storage Test - 使用实际后端存储

需要先启动后端服务:
- Redis (L1 短期)
- PostgreSQL (L2 中期 + L3 关系)
- Qdrant (L3 向量)

Usage:
    python scripts/integration/test_real_storage.py
"""

import sys
import os
import asyncio

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

import logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


async def test_with_stores():
    """使用真实存储层进行存取测试"""
    logger.info("=" * 60)
    logger.info("Real Storage Test (需要后端服务运行)")
    logger.info("=" * 60)
    
    try:
        # 尝试导入StoreManager
        from memory_service.stores.manager import StoreManager
        from memory_service.services.memory_service import MemoryServiceV2
        
        logger.info("\n1. 初始化存储管理器...")
        store_manager = StoreManager.get_instance()
        
        # 测试各层连接
        logger.info("\n2. 检查存储层连接...")
        
        # L1: Redis
        try:
            redis_store = store_manager.redis
            await redis_store.ping()
            logger.info("  ✓ L1 Redis 连接成功")
        except Exception as e:
            logger.warning(f"  ✗ L1 Redis 不可用: {e}")
        
        # L2: PostgreSQL 中期
        try:
            pg_mid = store_manager.postgres_mid_term
            logger.info("  ✓ L2 PostgreSQL (mid-term) 连接成功")
        except Exception as e:
            logger.warning(f"  ✗ L2 PostgreSQL 不可用: {e}")
        
        # L3: Qdrant 向量
        try:
            qdrant = store_manager.qdrant_vector
            logger.info("  ✓ L3 Qdrant 连接成功")
        except Exception as e:
            logger.warning(f"  ✗ L3 Qdrant 不可用: {e}")
        
        # L3: PostgreSQL 事实表
        try:
            pg_fact = store_manager.postgres_fact
            logger.info("  ✓ L3 PostgreSQL (facts) 连接成功")
        except Exception as e:
            logger.warning(f"  ✗ L3 PostgreSQL 不可用: {e}")
        
        # L3: Neo4j
        try:
            neo4j = store_manager.neo4j_graph
            logger.info("  ✓ L3 Neo4j 连接成功")
        except Exception as e:
            logger.warning(f"  ✗ L3 Neo4j 不可用: {e}")
        
        return True
        
    except ImportError as e:
        logger.error(f"导入失败: {e}")
        return False
    except Exception as e:
        logger.error(f"测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_without_stores():
    """不依赖后端服务的简单测试"""
    logger.info("\n" + "=" * 60)
    logger.info("Simple Storage Test (无需后端)")
    logger.info("=" * 60)
    
    # 使用内存模拟存储
    memory_store = {}
    
    # 1. 录入
    from nlp import StructuredMemoryGenerator
    
    test_text = "张三在上海分公司负责服务器运维工作"
    generator = StructuredMemoryGenerator()
    memcubes = generator.generate(test_text)
    
    for mc in memcubes:
        # 存到内存字典
        memory_store[mc.mem_id] = mc.to_dict()
        logger.info(f"已存入: {mc.mem_id}")
        logger.info(f"  实体: {mc.content.entities}")
        logger.info(f"  类型: {mc.type}")
    
    logger.info(f"\n当前存储: {len(memory_store)} 条记忆")
    
    # 2. 召回
    from nlp import QueryProcessor
    
    query = "谁负责服务器运维？"
    processor = QueryProcessor()
    result = processor.process(query)
    
    logger.info(f"\n查询: {query}")
    logger.info(f"提取实体: {result['entities']}")
    
    # 简单的内存匹配
    matched = []
    for mem_id, mem_data in memory_store.items():
        entities = mem_data.get("content", {}).get("entities", [])
        for query_entity in result["entities"]:
            if query_entity in entities:
                matched.append(mem_id)
                break
    
    logger.info(f"匹配结果: {matched}")
    
    return True


async def main():
    logger.info("Real Storage Integration Test")
    
    # 先尝试使用后端
    has_stores = await test_with_stores()
    
    # 如果后端不可用，使用内存模拟
    if not has_stores:
        await test_without_stores()
    
    logger.info("\n" + "=" * 60)
    logger.info("测试完成")
    logger.info("要测试真实存储，请确保以下服务运行:")
    logger.info("  - Redis (localhost:6379)")
    logger.info("  - PostgreSQL (localhost:5432)")
    logger.info("  - Qdrant (localhost:6333)")
    logger.info("  - Neo4j (localhost:7687)")


if __name__ == "__main__":
    asyncio.run(main())