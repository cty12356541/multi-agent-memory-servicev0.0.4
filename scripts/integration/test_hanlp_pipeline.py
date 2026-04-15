"""
HanLP NLP Pipeline Integration Test

Tests:
1. Memory Ingestion (text → MemCube)
2. Memory Recall (query → results)

Usage:
    python scripts/integration/test_hanlp_pipeline.py
"""

import sys
import os
import asyncio
import time
import logging

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


async def test_memory_ingestion():
    """Test: text → MemCube (NLP processing)"""
    logger.info("=" * 60)
    logger.info("Test 1: Memory Ingestion with HanLP")
    logger.info("=" * 60)
    
    try:
        from nlp import StructuredMemoryGenerator, get_hanlp_engine
        
        # Test text samples
        test_texts = [
            "2023年Q4技术会议讨论了服务器配置优化方案，主要涉及CPU和内存调整",
            "张三昨天在上海签了合同，合同金额为100万元",
            "用户喜欢吃辣的食物，尤其是四川菜和湖南菜",
        ]
        
        for text in test_texts:
            logger.info(f"\n输入文本: {text}")
            
            # Generate MemCube
            start = time.time()
            generator = StructuredMemoryGenerator()
            memcubes = generator.generate(text)
            elapsed = time.time() - start
            
            logger.info(f"处理时间: {elapsed*1000:.2f}ms")
            logger.info(f"生成了 {len(memcubes)} 个记忆块")
            
            for mc in memcubes:
                logger.info(f"  - mem_id: {mc.mem_id}")
                logger.info(f"  - entities: {mc.content.entities}")
                logger.info(f"  - entity_types: {mc.content.entity_types}")
                logger.info(f"  - relations: {mc.content.relations}")
                logger.info(f"  - keywords: {mc.content.keywords}")
                logger.info(f"  - temporal: {mc.content.temporal}")
        
        return True
        
    except Exception as e:
        logger.error(f"Memory ingestion test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_memory_recall():
    """Test: query → NLP analysis → results"""
    logger.info("\n" + "=" * 60)
    logger.info("Test 2: Memory Recall with Query Processor")
    logger.info("=" * 60)
    
    try:
        from nlp import QueryProcessor, process_query
        
        # Test queries
        test_queries = [
            "怎么修复网络问题",
            "上周关于服务器报错的解决方案",
            "张三签订合同的情况",
        ]
        
        for query in test_queries:
            logger.info(f"\n查询: {query}")
            
            start = time.time()
            result = process_query(query)
            elapsed = time.time() - start
            
            logger.info(f"处理时间: {elapsed*1000:.2f}ms")
            logger.info(f"  - 核心实体: {result['entities']}")
            logger.info(f"  - 动作: {result['actions']}")
            logger.info(f"  - 时间范围: {result['time_range']}")
            logger.info(f"  - 重写查询: {result['rewritten']}")
            logger.info(f"  - 过滤器: {result['filters']}")
        
        return True
        
    except Exception as e:
        logger.error(f"Memory recall test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_semantic_chunking():
    """Test: semantic text chunking"""
    logger.info("\n" + "=" * 60)
    logger.info("Test 3: Semantic Chunking")
    logger.info("=" * 60)
    
    try:
        from nlp import SemanticChunker
        
        # Long text
        text = """
        
        第一段：这是一个关于服务器配置的说明文档。服务器的CPU需要选择高性能的型号，内存建议32GB以上。
        
        第二段：网络配置也很重要。建议使用千兆网卡，并且配置冗余。
        
        第三段：存储方面，SSD是首选。建议使用NVMe协议的SSD，性能会更好。
        
        第四段：最后是监控。需要配置监控系统来监控服务器的运行状态。
        
        """.strip()
        
        logger.info(f"输入文本长度: {len(text)} 字符")
        
        start = time.time()
        chunker = SemanticChunker(chunk_size=200, chunk_overlap=30)
        chunks = chunker.chunk(text)
        elapsed = time.time() - start
        
        logger.info(f"处理时间: {elapsed*1000:.2f}ms")
        logger.info(f"生成了 {len(chunks)} 个语义块")
        
        for i, chunk in enumerate(chunks):
            logger.info(f"\n块 {i+1}:")
            logger.info(f"  - 长度: {len(chunk['text'])} 字符")
            logger.info(f"  - 评分: {chunk['score']}")
            logger.info(f"  - 内容: {chunk['text'][:80]}...")
        
        return True
        
    except Exception as e:
        logger.error(f"Semantic chunking test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_ner():
    """Test: Named Entity Recognition"""
    logger.info("\n" + "=" * 60)
    logger.info("Test 4: Named Entity Recognition")
    logger.info("=" * 60)
    
    try:
        from nlp import get_hanlp_engine
        
        hanlp = get_hanlp_engine()
        
        test_texts = [
            "张三昨天在上海签了合同",
            "2023年Q4技术会议讨论了服务器配置优化方案",
            "北京总部将在下周举办产品发布会",
        ]
        
        for text in test_texts:
            logger.info(f"\n文本: {text}")
            
            # Entities
            entities = hanlp.extract_entities(text)
            logger.info(f"  实体: {entities}")
            
            # Keywords
            keywords = hanlp.extract_keywords(text)
            logger.info(f"  关键词: {keywords}")
            
            # Relations
            relations = hanlp.extract_relations(text)
            logger.info(f"  关系: {relations}")
            
            # Dependencies
            deps = hanlp.parse_dependencies(text)
            logger.info(f"  依存: {deps}")
        
        return True
        
    except Exception as e:
        logger.error(f"NER test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def main():
    """Run all tests"""
    logger.info("HanLP NLP Pipeline Integration Test")
    logger.info("=" * 60)
    
    results = []
    
    # Test 1: Memory Ingestion
    results.append(("Memory Ingestion", await test_memory_ingestion()))
    
    # Test 2: Memory Recall
    results.append(("Memory Recall", await test_memory_recall()))
    
    # Test 3: Semantic Chunking
    results.append(("Semantic Chunking", await test_semantic_chunking()))
    
    # Test 4: NER
    results.append(("Named Entity Recognition", await test_ner()))
    
    # Summary
    logger.info("\n" + "=" * 60)
    logger.info("Test Summary")
    logger.info("=" * 60)
    
    for name, passed in results:
        status = "✅ PASSED" if passed else "❌ FAILED"
        logger.info(f"{name}: {status}")
    
    all_passed = all(r[1] for r in results)
    logger.info("\n" + ("全部通过!" if all_passed else "有测试失败!"))
    
    return all_passed


if __name__ == "__main__":
    result = asyncio.run(main())
    sys.exit(0 if result else 1)