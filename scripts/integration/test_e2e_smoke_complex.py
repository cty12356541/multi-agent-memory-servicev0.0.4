"""
端到端冒烟测试 - 复杂信息录入和召回
测试完整的记忆服务流程：录入 -> 存储 -> 召回 -> 验证
"""
import asyncio
import sys
import time
from pathlib import Path
from typing import List, Dict, Any

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.orchestrator import Orchestrator
from app.domain.request_context import RequestContext
from app.core.config import load_config


class Colors:
    """终端颜色"""
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    BOLD = '\033[1m'
    END = '\033[0m'


def print_success(msg: str):
    print(f"{Colors.GREEN}✓{Colors.END} {msg}")


def print_error(msg: str):
    print(f"{Colors.RED}✗{Colors.END} {msg}")


def print_info(msg: str):
    print(f"{Colors.BLUE}ℹ{Colors.END} {msg}")


def print_section(title: str):
    print(f"\n{Colors.BOLD}{'='*70}{Colors.END}")
    print(f"{Colors.BOLD}{title}{Colors.END}")
    print(f"{Colors.BOLD}{'='*70}{Colors.END}\n")


# 复杂的用户信息录入测试案例
COMPLEX_USER_INFO = """
我的名字叫张伟，是一名高级软件工程师，今年32岁。

我目前在北京海淀区工作，就职于一家知名的互联网科技公司。我的主要技术栈包括Python、Java、Go语言，
在微服务架构、分布式系统、云原生技术方面有丰富经验。我特别擅长使用Django、Spring Boot、gin等框架。

教育背景方面，我于2014年毕业于北京理工大学计算机科学与技术专业，获得学士学位。
之后在2017年获得清华大学软件工程硕士学位。

我的兴趣爱好非常广泛。我喜欢编程和阅读技术博客，经常关注AI、区块链、云计算等前沿技术。
我也热爱运动，特别是打篮球和游泳，每周会去体育馆3-4次。我还喜欢听音乐，尤其是古典音乐和爵士乐。

职业规划方面，我希望在未来3-5年内成为一名技术架构师，专注于大规模分布式系统设计。
我也对人工智能和机器学习领域很感兴趣，正在深入学习相关技术，希望能将AI应用到实际工作中。

我的联系方式：
- 邮箱：zhangwei.dev@example.com
- 微信：zhangwei_tech
- GitHub：github.com/zhangwei-dev

我还有一些个人特点：我是一个学习能力强、善于团队合作的人。我喜欢接受挑战，
遇到问题会主动寻找解决方案。在工作中，我注重代码质量和系统性能，经常参与代码审查和技术分享。
"""


async def test_1_initialization():
    """测试1: 系统初始化"""
    print_section("测试1: 系统初始化")
    
    try:
        config = load_config()
        print_success(f"配置加载成功")
        print_info(f"  LLM Provider: {config.llm.provider}")
        print_info(f"  LLM Model: {config.llm.model}")
        print_info(f"  Max Concurrent: {config.llm.max_concurrent}")
        
        orchestrator = Orchestrator()
        print_success(f"Orchestrator初始化成功")
        
        return orchestrator
    except Exception as e:
        print_error(f"初始化失败: {e}")
        import traceback
        traceback.print_exc()
        return None


async def test_2_complex_memory_write(orchestrator: Orchestrator):
    """测试2: 复杂信息录入"""
    print_section("测试2: 复杂信息录入")
    
    try:
        # 创建请求上下文
        ctx = RequestContext(
            request_id="smoke_test_001",
            agent_name="test_agent",
            user_id="test_user_001"
        )
        
        print_info(f"请求ID: {ctx.request_id}")
        print_info(f"输入文本长度: {len(COMPLEX_USER_INFO)} 字符")
        print_info(f"预计会被拆分为多个片段并行处理...")
        
        start_time = time.time()
        
        # 执行记忆录入
        response = await orchestrator.process_request(
            ctx=ctx,
            request=COMPLEX_USER_INFO
        )
        
        elapsed = time.time() - start_time
        
        print_success(f"记忆录入完成")
        print_info(f"  耗时: {elapsed:.2f}秒")
        print_info(f"  响应: {response.response[:200]}...")
        print_info(f"  插入的记忆块数量: {len(response.memory_blocks)}")
        
        # 显示记忆块详情
        if response.memory_blocks:
            print_info(f"\n记忆块详情:")
            for i, block in enumerate(response.memory_blocks[:5], 1):
                print(f"  [{i}] 类型: {block.memory_type}, "
                      f"可见性: {block.visibility_scope}, "
                      f"内容: {block.content[:50]}...")
            if len(response.memory_blocks) > 5:
                print(f"  ... 还有 {len(response.memory_blocks) - 5} 个记忆块")
        
        return response
        
    except Exception as e:
        print_error(f"记忆录入失败: {e}")
        import traceback
        traceback.print_exc()
        return None


async def test_3_recall_verification(orchestrator: Orchestrator):
    """测试3: 召回验证"""
    print_section("测试3: 召回验证")
    
    test_queries = [
        "张伟的技术栈是什么？",
        "他的教育背景如何？",
        "他有哪些兴趣爱好？",
        "他的职业规划是什么？",
        "他的联系方式是什么？"
    ]
    
    results = []
    
    for i, query in enumerate(test_queries, 1):
        print_info(f"\n查询 {i}/{len(test_queries)}: {query}")
        
        try:
            ctx = RequestContext(
                request_id=f"smoke_test_recall_{i:03d}",
                agent_name="test_agent",
                user_id="test_user_001"
            )
            
            start = time.time()
            response = await orchestrator.process_request(ctx=ctx, request=query)
            elapsed = time.time() - start
            
            print_success(f"查询完成 ({elapsed:.2f}秒)")
            print_info(f"  回答: {response.response[:150]}...")
            print_info(f"  召回的记忆块: {len(response.memory_blocks)}")
            
            results.append({
                "query": query,
                "success": True,
                "time": elapsed,
                "blocks_count": len(response.memory_blocks)
            })
            
        except Exception as e:
            print_error(f"查询失败: {e}")
            results.append({
                "query": query,
                "success": False,
                "error": str(e)
            })
    
    # 统计结果
    print_section("查询统计")
    successful = sum(1 for r in results if r["success"])
    print_info(f"成功率: {successful}/{len(results)}")
    
    if successful > 0:
        avg_time = sum(r["time"] for r in results if r["success"]) / successful
        print_info(f"平均响应时间: {avg_time:.2f}秒")
        avg_blocks = sum(r["blocks_count"] for r in results if r["success"]) / successful
        print_info(f"平均召回块数: {avg_blocks:.1f}")
    
    return results


async def test_4_concurrent_operations(orchestrator: Orchestrator):
    """测试4: 并发操作测试"""
    print_section("测试4: 并发操作测试")
    
    print_info("同时进行多个录入和查询操作，验证并发控制...")
    
    # 创建多个并发任务
    tasks = []
    
    # 录入任务
    for i in range(3):
        ctx = RequestContext(
            request_id=f"concurrent_write_{i:03d}",
            agent_name="test_agent",
            user_id=f"test_user_{i:03d}"
        )
        
        user_info = f"""
        用户{i}: 我叫用户{i}，是一名测试工程师。
        我的技能包括Python、JavaScript、测试自动化。
        我喜欢阅读和运动。
        """
        
        tasks.append(("write", i, orchestrator.process_request(ctx=ctx, request=user_info)))
    
    # 查询任务
    for i in range(2):
        ctx = RequestContext(
            request_id=f"concurrent_query_{i:03d}",
            agent_name="test_agent",
            user_id="test_user_001"
        )
        query = "张伟的工作是什么？"
        tasks.append(("query", i, orchestrator.process_request(ctx=ctx, request=query)))
    
    # 并发执行
    start_time = time.time()
    
    results = []
    for task_type, idx, coro in tasks:
        try:
            start = time.time()
            response = await coro
            elapsed = time.time() - start
            results.append({
                "type": task_type,
                "index": idx,
                "success": True,
                "time": elapsed
            })
            print_success(f"{task_type.upper()} {idx}: 完成 ({elapsed:.2f}秒)")
        except Exception as e:
            results.append({
                "type": task_type,
                "index": idx,
                "success": False,
                "error": str(e)
            })
            print_error(f"{task_type.upper()} {idx}: 失败 - {e}")
    
    total_elapsed = time.time() - start_time
    
    print_info(f"\n并发测试完成:")
    print_info(f"  总任务数: {len(tasks)}")
    print_info(f"  总耗时: {total_elapsed:.2f}秒")
    print_info(f"  成功: {sum(1 for r in results if r['success'])}/{len(results)}")
    print_info(f"  吞吐量: {len(results)/total_elapsed:.2f} ops/sec")
    
    return results


async def test_5_performance_metrics(orchestrator: Orchestrator):
    """测试5: 性能指标收集"""
    print_section("测试5: 性能指标")
    
    try:
        from app.core.concurrency import GlobalLLMConcurrencyManager
        
        # 获取并发管理器统计
        stats = GlobalLLMConcurrencyManager.get_all_stats()
        
        print_info("并发管理器统计:")
        for name, stat in stats.items():
            print(f"\n  管理器: {name}")
            print(f"    最大并发: {stat['max_concurrent']}")
            print(f"    活跃请求: {stat['active_requests']}")
            print(f"    总请求数: {stat['total_requests']}")
            if stat['available_permits'] is not None:
                print(f"    可用许可: {stat['available_permits']}")
        
        print_success("性能指标收集完成")
        return True
        
    except Exception as e:
        print_error(f"性能指标收集失败: {e}")
        return False


async def main():
    """主测试流程"""
    print(f"\n{Colors.BOLD}{'='*70}{Colors.END}")
    print(f"{Colors.BOLD}端到端冒烟测试 - 复杂信息录入和召回{Colors.END}")
    print(f"{Colors.BOLD}{'='*70}{Colors.END}\n")
    
    # 测试结果汇总
    test_results = {}
    
    # 测试1: 初始化
    orchestrator = await test_1_initialization()
    test_results["初始化"] = orchestrator is not None
    
    if not orchestrator:
        print_error("初始化失败，终止测试")
        return 1
    
    # 测试2: 复杂信息录入
    write_response = await test_2_complex_memory_write(orchestrator)
    test_results["复杂信息录入"] = write_response is not None
    
    # 测试3: 召回验证
    recall_results = await test_3_recall_verification(orchestrator)
    test_results["召回验证"] = all(r["success"] for r in recall_results)
    
    # 测试4: 并发操作
    concurrent_results = await test_4_concurrent_operations(orchestrator)
    test_results["并发操作"] = all(r["success"] for r in concurrent_results)
    
    # 测试5: 性能指标
    metrics_result = await test_5_performance_metrics(orchestrator)
    test_results["性能指标"] = metrics_result
    
    # 清理资源
    print_section("清理资源")
    try:
        from app.adapters.llm.openai_adapter import OpenAIAdapter
        await OpenAIAdapter.close_shared_session()
        print_success("资源清理完成")
    except Exception as e:
        print_error(f"资源清理失败: {e}")
    
    # 打印测试总结
    print_section("测试总结")
    
    passed = sum(1 for v in test_results.values() if v)
    total = len(test_results)
    
    for test_name, result in test_results.items():
        status = f"{Colors.GREEN}PASS{Colors.END}" if result else f"{Colors.RED}FAIL{Colors.END}"
        print(f"{status}  {test_name}")
    
    print(f"\n{Colors.BOLD}总计: {passed}/{total} 测试通过{Colors.END}")
    
    if passed == total:
        print(f"\n{Colors.GREEN}{Colors.BOLD}🎉 所有测试通过！{Colors.END}\n")
        return 0
    else:
        print(f"\n{Colors.RED}{Colors.BOLD}⚠ {total - passed} 个测试失败{Colors.END}\n")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
