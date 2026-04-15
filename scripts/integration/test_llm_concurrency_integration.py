"""
LLM并发和架构集成测试
测试新的LLM工厂、并发控制、连接池等功能
"""
import asyncio
import logging
import sys
import time
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.adapters.llm.factory import build_llm_adapter
from app.core.config import load_config
from app.core.concurrency import GlobalLLMConcurrencyManager, gather_with_concurrency
from app.adapters.llm.base import LLMMessage

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def test_1_llm_factory():
    """测试1: LLM工厂功能"""
    print("\n" + "="*70)
    print("测试1: LLM工厂功能")
    print("="*70)
    
    try:
        config = load_config()
        adapter = build_llm_adapter(config.llm)
        
        print(f"✓ 成功创建LLM adapter")
        print(f"  - Provider: {config.llm.provider}")
        print(f"  - Model: {config.llm.model}")
        print(f"  - Base URL: {config.llm.base_url}")
        print(f"  - Use Connection Pool: {config.llm.use_connection_pool}")
        print(f"  - Max Concurrent: {config.llm.max_concurrent}")
        
        return True
    except Exception as e:
        print(f"✗ LLM工厂测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_2_concurrent_requests():
    """测试2: 并发LLM请求"""
    print("\n" + "="*70)
    print("测试2: 并发LLM请求 (测试并发控制)")
    print("="*70)
    
    try:
        config = load_config()
        adapter = build_llm_adapter(config.llm)
        
        # 创建多个测试请求
        messages = [
            [LLMMessage(role="user", content=f"请用一句话介绍：{topic}")]
            for topic in ["人工智能", "机器学习", "深度学习", "自然语言处理", "计算机视觉"]
        ]
        
        print(f"\n发送 {len(messages)} 个并发请求...")
        
        # 使用并发管理器
        max_concurrent = config.llm.max_concurrent or 12
        print(f"最大并发数: {max_concurrent}")
        
        start_time = time.time()
        
        # 使用gather_with_concurrency执行并发请求
        async def make_request(msgs):
            try:
                response = await adapter.generate(msgs, max_tokens=100)
                return {"success": True, "content": response.content[:50], "tokens": response.tokens_used}
            except Exception as e:
                return {"success": False, "error": str(e)}
        
        results = await gather_with_concurrency(
            [make_request(msg) for msg in messages],
            max_concurrent=max_concurrent
        )
        
        elapsed = time.time() - start_time
        
        # 统计结果
        successful = sum(1 for r in results if r["success"])
        failed = len(results) - successful
        
        print(f"\n结果:")
        print(f"  ✓ 成功: {successful}/{len(results)}")
        print(f"  ✗ 失败: {failed}/{len(results)}")
        print(f"  ⏱ 总耗时: {elapsed:.2f}秒")
        print(f"  📊 吞吐量: {len(results)/elapsed:.2f} 请求/秒")
        
        # 显示部分结果
        print(f"\n前3个结果:")
        for i, r in enumerate(results[:3]):
            if r["success"]:
                print(f"  {i+1}. {r['content']}...")
            else:
                print(f"  {i+1}. 失败: {r.get('error', 'Unknown')}")
        
        return successful == len(results)
        
    except Exception as e:
        print(f"✗ 并发请求测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_3_connection_pool():
    """测试3: 连接池功能"""
    print("\n" + "="*70)
    print("测试3: 连接池功能")
    print("="*70)
    
    try:
        config = load_config()
        adapter = build_llm_adapter(config.llm)
        
        # 检查adapter是否有连接池
        if hasattr(adapter, '_use_connection_pool'):
            print(f"✓ Adapter支持连接池")
            print(f"  - 启用状态: {adapter._use_connection_pool}")
            
            if adapter._use_connection_pool:
                print(f"  - 使用共享连接池")
                
                # 执行多个请求，验证连接复用
                print(f"\n执行多个请求验证连接复用...")
                for i in range(3):
                    start = time.time()
                    response = await adapter.generate(
                        [LLMMessage(role="user", content=f"测试请求{i+1}")],
                        max_tokens=50
                    )
                    elapsed = time.time() - start
                    print(f"  请求{i+1}: {elapsed:.2f}秒")
                
                print(f"\n✓ 连接池测试通过")
                return True
        else:
            print(f"⚠ Adapter不支持连接池（旧版本）")
            return True
            
    except Exception as e:
        print(f"✗ 连接池测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_4_parallel_chunk_processing():
    """测试4: 并行chunk处理（模拟RequestInterpreter的场景）"""
    print("\n" + "="*70)
    print("测试4: 并行Chunk处理")
    print("="*70)
    
    try:
        config = load_config()
        adapter = build_llm_adapter(config.llm)
        
        # 模拟多个chunks
        chunks = [
            "我叫张三，今年25岁，是一名软件工程师",
            "我住在北京，喜欢编程和阅读",
            "我擅长Python和Java，正在学习AI技术",
            "我的爱好是打篮球和听音乐",
            "我梦想成为一名优秀的架构师"
        ]
        
        print(f"\n模拟并行处理 {len(chunks)} 个chunks...")
        
        # 使用并发管理器并行处理
        max_concurrent = config.llm.max_concurrent or 12
        
        async def process_chunk(chunk: str, index: int):
            try:
                async with GlobalLLMConcurrencyManager.get_default(max_concurrent).acquire():
                    start = time.time()
                    response = await adapter.generate(
                        [LLMMessage(role="user", content=f"请提取关键信息：{chunk}")],
                        max_tokens=100
                    )
                    elapsed = time.time() - start
                    return {
                        "index": index,
                        "success": True,
                        "elapsed": elapsed,
                        "result": response.content[:50]
                    }
            except Exception as e:
                return {"index": index, "success": False, "error": str(e)}
        
        start_time = time.time()
        results = await asyncio.gather(*[
            process_chunk(chunk, i) for i, chunk in enumerate(chunks)
        ])
        total_elapsed = time.time() - start_time
        
        # 统计结果
        successful = sum(1 for r in results if r["success"])
        
        print(f"\n结果:")
        print(f"  ✓ 成功: {successful}/{len(chunks)}")
        print(f"  ⏱ 总耗时: {total_elapsed:.2f}秒")
        print(f"  📊 平均每个: {total_elapsed/len(chunks):.2f}秒")
        
        if successful == len(chunks):
            print(f"\n✓ 并行chunk处理测试通过")
            return True
        else:
            print(f"\n✗ 部分chunk处理失败")
            return False
            
    except Exception as e:
        print(f"✗ 并行chunk处理测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_5_concurrency_manager_stats():
    """测试5: 并发管理器统计"""
    print("\n" + "="*70)
    print("测试5: 并发管理器统计")
    print("="*70)
    
    try:
        # 获取所有管理器的统计信息
        stats = GlobalLLMConcurrencyManager.get_all_stats()
        
        print(f"\n并发管理器统计:")
        for name, stat in stats.items():
            print(f"\n  管理器: {name}")
            print(f"    - 最大并发: {stat['max_concurrent']}")
            print(f"    - 活跃请求: {stat['active_requests']}")
            print(f"    - 总请求数: {stat['total_requests']}")
            if stat['available_permits'] is not None:
                print(f"    - 可用许可: {stat['available_permits']}")
        
        print(f"\n✓ 并发管理器统计测试通过")
        return True
        
    except Exception as e:
        print(f"✗ 并发管理器统计测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_6_cleanup():
    """测试6: 清理资源"""
    print("\n" + "="*70)
    print("测试6: 清理资源")
    print("="*70)
    
    try:
        # 清理共享session
        from app.adapters.llm.openai_adapter import OpenAIAdapter
        await OpenAIAdapter.close_shared_session()
        
        print(f"✓ 资源清理完成")
        return True
        
    except Exception as e:
        print(f"✗ 资源清理失败: {e}")
        return False


async def main():
    """运行所有集成测试"""
    print("\n" + "="*70)
    print("LLM并发和架构集成测试套件")
    print("="*70)
    
    tests = [
        ("LLM工厂功能", test_1_llm_factory),
        ("并发LLM请求", test_2_concurrent_requests),
        ("连接池功能", test_3_connection_pool),
        ("并行Chunk处理", test_4_parallel_chunk_processing),
        ("并发管理器统计", test_5_concurrency_manager_stats),
        ("清理资源", test_6_cleanup),
    ]
    
    results = []
    
    for name, test_func in tests:
        try:
            result = await test_func()
            results.append((name, result))
        except Exception as e:
            logger.error(f"测试 {name} 异常: {e}")
            results.append((name, False))
    
    # 打印汇总
    print("\n" + "="*70)
    print("测试结果汇总")
    print("="*70)
    
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for name, result in results:
        status = "✓ 通过" if result else "✗ 失败"
        print(f"{status:<10} {name}")
    
    print("\n" + "="*70)
    print(f"总计: {passed}/{total} 测试通过")
    print("="*70)
    
    if passed == total:
        print("\n🎉 所有测试通过！")
        return 0
    else:
        print(f"\n⚠ {total - passed} 个测试失败")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
