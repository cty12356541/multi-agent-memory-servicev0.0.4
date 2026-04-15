"""
简化的冒烟测试 - 专注于Qwen并发和核心功能
"""
import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.adapters.llm.factory import build_llm_adapter
from app.core.config import load_config
from app.core.concurrency import GlobalLLMConcurrencyManager
from app.adapters.llm.base import LLMMessage


def print_success(msg: str):
    print(f"[OK] {msg}")


def print_error(msg: str):
    print(f"[FAIL] {msg}")


def print_info(msg: str):
    print(f"[INFO] {msg}")


def print_section(title: str):
    print(f"\n{'='*70}")
    print(f"{title}")
    print(f"{'='*70}\n")


# 测试用例
LONG_TEXT = """
我叫张伟，是一名高级软件工程师，今年32岁。我目前在北京海淀区工作，就职于一家知名的互联网科技公司。

我的主要技术栈包括Python、Java、Go语言，在微服务架构、分布式系统、云原生技术方面有丰富经验。
我特别擅长使用Django、Spring Boot、gin等框架。

教育背景方面，我于2014年毕业于北京理工大学计算机科学与技术专业，获得学士学位。
之后在2017年获得清华大学软件工程硕士学位。

我的兴趣爱好非常广泛。我喜欢编程和阅读技术博客，经常关注AI、区块链、云计算等前沿技术。
我也热爱运动，特别是打篮球和游泳，每周会去体育馆3-4次。我还喜欢听音乐，尤其是古典音乐和爵士乐。

职业规划方面，我希望在未来3-5年内成为一名技术架构师，专注于大规模分布式系统设计。
我也对人工智能和机器学习领域很感兴趣，正在深入学习相关技术。
"""


async def test_1_single_request():
    """测试1: 单个LLM请求"""
    print_section("测试1: 单个LLM请求")
    
    try:
        config = load_config()
        adapter = build_llm_adapter(config.llm)
        
        messages = [LLMMessage(role="user", content="请用一句话介绍人工智能")]
        
        start = time.time()
        response = await adapter.generate(messages, max_tokens=100)
        elapsed = time.time() - start
        
        print_success(f"单个请求完成 ({elapsed:.2f}秒)")
        print_info(f"  响应: {response.content[:100]}...")
        print_info(f"  Tokens: {response.tokens_used}")
        
        return True
    except Exception as e:
        print_error(f"单个请求失败: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_2_concurrent_requests():
    """测试2: 并发LLM请求（验证Qwen并发）"""
    print_section("测试2: 并发LLM请求")
    
    try:
        config = load_config()
        adapter = build_llm_adapter(config.llm)
        
        # 创建多个测试请求
        queries = [
            "什么是机器学习？",
            "什么是深度学习？", 
            "什么是自然语言处理？",
            "什么是计算机视觉？",
            "什么是强化学习？"
        ]
        
        max_concurrent = config.llm.max_concurrent or 12
        print_info(f"最大并发数: {max_concurrent}")
        print_info(f"发送 {len(queries)} 个并发请求...")
        
        async def make_request(query: str, idx: int):
            try:
                async with GlobalLLMConcurrencyManager.get_default(max_concurrent).acquire():
                    start = time.time()
                    response = await adapter.generate(
                        [LLMMessage(role="user", content=query)],
                        max_tokens=50
                    )
                    elapsed = time.time() - start
                    return {
                        "idx": idx,
                        "query": query,
                        "success": True,
                        "time": elapsed,
                        "tokens": response.tokens_used
                    }
            except Exception as e:
                return {
                    "idx": idx,
                    "query": query,
                    "success": False,
                    "error": str(e)
                }
        
        start_time = time.time()
        results = await asyncio.gather(*[
            make_request(q, i) for i, q in enumerate(queries)
        ])
        total_time = time.time() - start_time
        
        successful = sum(1 for r in results if r["success"])
        
        print_success(f"并发请求完成")
        print_info(f"  成功: {successful}/{len(queries)}")
        print_info(f"  总耗时: {total_time:.2f}秒")
        print_info(f"  吞吐量: {len(queries)/total_time:.2f} req/s")
        
        # 显示前3个结果
        print_info(f"\n前3个结果:")
        for r in sorted(results, key=lambda x: x["idx"])[:3]:
            if r["success"]:
                print(f"  [{r['idx']}] {r['query'][:20]}... - {r['time']:.2f}秒")
            else:
                print(f"  [{r['idx']}] {r['query'][:20]}... - 失败")
        
        return successful == len(queries)
        
    except Exception as e:
        print_error(f"并发请求失败: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_3_parallel_chunks():
    """测试3: 并行Chunk处理（模拟真实场景）"""
    print_section("测试3: 并行Chunk处理")
    
    try:
        config = load_config()
        adapter = build_llm_adapter(config.llm)
        
        # 将长文本分成多个chunks
        chunks = [
            LONG_TEXT[i:i+200] for i in range(0, len(LONG_TEXT), 200)
        ]
        
        print_info(f"将文本拆分为 {len(chunks)} 个chunks")
        print_info(f"并行处理chunks（并发限制: {config.llm.max_concurrent or 12}）...")
        
        max_concurrent = config.llm.max_concurrent or 12
        
        async def process_chunk(chunk: str, idx: int):
            try:
                async with GlobalLLMConcurrencyManager.get_default(max_concurrent).acquire():
                    start = time.time()
                    response = await adapter.generate(
                        [LLMMessage(role="user", content=f"请提取关键信息：{chunk}")],
                        max_tokens=100
                    )
                    elapsed = time.time() - start
                    return {
                        "idx": idx,
                        "success": True,
                        "time": elapsed,
                        "result_length": len(response.content)
                    }
            except Exception as e:
                return {
                    "idx": idx,
                    "success": False,
                    "error": str(e)
                }
        
        start_time = time.time()
        results = await asyncio.gather(*[
            process_chunk(chunk, i) for i, chunk in enumerate(chunks)
        ])
        total_time = time.time() - start_time
        
        successful = sum(1 for r in results if r["success"])
        
        print_success(f"并行Chunk处理完成")
        print_info(f"  成功: {successful}/{len(chunks)}")
        print_info(f"  总耗时: {total_time:.2f}秒")
        print_info(f"  平均每个: {total_time/len(chunks):.2f}秒")
        
        # 估算性能提升
        serial_time = sum(r["time"] for r in results if r["success"])
        speedup = serial_time / total_time if total_time > 0 else 1
        print_info(f"  加速比: {speedup:.1f}x")
        
        return successful == len(chunks)
        
    except Exception as e:
        print_error(f"并行Chunk处理失败: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_4_concurrency_stats():
    """测试4: 并发管理器统计"""
    print_section("测试4: 并发管理器统计")
    
    try:
        stats = GlobalLLMConcurrencyManager.get_all_stats()
        
        print_info("并发管理器统计:")
        for name, stat in stats.items():
            print(f"\n  管理器: {name}")
            print(f"    最大并发: {stat['max_concurrent']}")
            print(f"    活跃请求: {stat['active_requests']}")
            print(f"    总请求数: {stat['total_requests']}")
            if stat['available_permits'] is not None:
                print(f"    可用许可: {stat['available_permits']}")
        
        print_success("并发管理器统计成功")
        return True
        
    except Exception as e:
        print_error(f"并发管理器统计失败: {e}")
        return False


async def test_5_connection_pool():
    """测试5: 连接池验证"""
    print_section("测试5: 连接池验证")
    
    try:
        config = load_config()
        adapter = build_llm_adapter(config.llm)
        
        if hasattr(adapter, '_use_connection_pool'):
            print_info(f"连接池支持: {adapter._use_connection_pool}")
            
            if adapter._use_connection_pool and hasattr(adapter.__class__, '_shared_session'):
                session = adapter.__class__._shared_session
                if session and not session.closed:
                    print_success("共享连接池已启用并正在使用")
                    print_info("  连接池状态: 活跃")
                    return True
                else:
                    print_info("连接池已启用但尚未创建")
                    return True
            else:
                print_info("连接池未启用（使用独立session）")
                return True
        else:
            print_info("Adapter不支持连接池（旧版本）")
            return True
            
    except Exception as e:
        print_error(f"连接池验证失败: {e}")
        return False


async def test_6_cleanup():
    """测试6: 资源清理"""
    print_section("测试6: 资源清理")
    
    try:
        from app.adapters.llm.openai_adapter import OpenAIAdapter
        await OpenAIAdapter.close_shared_session()
        print_success("资源清理完成")
        return True
    except Exception as e:
        print_error(f"资源清理失败: {e}")
        return False


async def main():
    """主测试流程"""
    print(f"\n{'='*70}")
    print("简化冒烟测试 - Qwen并发和核心功能")
    print(f"{'='*70}\n")
    
    # 测试结果汇总
    test_results = {}
    
    # 执行所有测试
    tests = [
        ("单个LLM请求", test_1_single_request),
        ("并发LLM请求", test_2_concurrent_requests),
        ("并行Chunk处理", test_3_parallel_chunks),
        ("并发管理器统计", test_4_concurrency_stats),
        ("连接池验证", test_5_connection_pool),
        ("资源清理", test_6_cleanup),
    ]
    
    for test_name, test_func in tests:
        result = await test_func()
        test_results[test_name] = result
        await asyncio.sleep(0.5)  # 稍作停顿
    
    # 打印测试总结
    print_section("测试总结")
    
    passed = sum(1 for v in test_results.values() if v)
    total = len(test_results)
    
    for test_name, result in test_results.items():
        status = "PASS" if result else "FAIL"
        print(f"{status}  {test_name}")
    
    print(f"\n总计: {passed}/{total} 测试通过")
    
    if passed == total:
        print(f"\n*** 所有测试通过！***\n")
        return 0
    else:
        print(f"\n*** {total - passed} 个测试失败 ***\n")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
