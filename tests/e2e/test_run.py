"""
记忆服务 E2E 测试运行脚本

直接运行测试，无需 pytest fixtures
用法: python tests/e2e/test_run.py
"""

import asyncio
import time
import sys
import os
from typing import List, Dict, Any

# 获取项目根目录 (硬编码路径以确保可靠)
project_root = r"D:\公司项目\multi-agent-memory-servicev0.0.3"
src_dir = os.path.join(project_root, "src")

# 添加到 sys.path
paths_to_add = [src_dir, project_root]
for p in paths_to_add:
    if p and p not in sys.path:
        sys.path.insert(0, p)

# 切换工作目录
os.chdir(project_root)

# 测试用例
TEST_CASES = [
    {
        "name": "基础中文写入",
        "write": "我最喜欢吃的水果是苹果",
        "recall": "我最喜欢吃什么?",
        "expected": "苹果",
    },
    {
        "name": "数字记忆",
        "write": "我的手机号是13812345678",
        "recall": "我的手机号是多少?",
        "expected": "138",
    },
    {
        "name": "事实记忆",
        "write": "北京是中国的首都",
        "recall": "北京是什么?",
        "expected": "首都",
    },
    {
        "name": "多义词分辨",
        "write": "我喜欢看科幻电影",
        "recall": "我喜欢看什么类型的电影?",
        "expected": "科幻",
    },
    {
        "name": "英文记忆",
        "write": "My favorite color is blue",
        "recall": "What is my favorite color?",
        "expected": "blue",
    },
    {
        "name": "工作记忆",
        "write": "我最近在做一个AI项目",
        "recall": "我最近在做什么?",
        "expected": "AI项目",
    },
    {
        "name": "地名记忆",
        "write": "我住在上海浦东",
        "recall": "我住在哪里?",
        "expected": "上海",
    },
    {
        "name": "时间记忆",
        "write": "明天下午三点开会",
        "recall": "什么时候开会?",
        "expected": "三点",
    },
]


async def run_tests():
    """运行测试"""
    from memory_service.main import get_orchestrator
    
    print("\n" + "=" * 60)
    print("记忆服务 E2E 测试")
    print("=" * 60)
    print("\n确保依赖服务已启动:")
    print("  docker-compose up -d\n")
    
    # 获取编排器
    try:
        orch = get_orchestrator()
        print("✓ 编排器已就绪\n")
    except Exception as e:
        print(f"✗ 无法获取编排器: {e}")
        print("\n请先启动服务:")
        print("  1. cd D:\\公司项目\\multi-agent-memory-servicev0.0.3")
        print("  2. docker-compose up -d")
        print("  3. python -m uvicorn memory_service.main:app --reload")
        return
    
    namespace = "test/e2e"
    agent_id = "test_runner"
    
    results: List[Dict[str, Any]] = []
    
    for i, tc in enumerate(TEST_CASES, 1):
        name = tc["name"]
        write = tc["write"]
        recall = tc["recall"]
        expected = tc.get("expected", "")
        
        print(f"\n[{i}/{len(TEST_CASES)}] {name}")
        print(f"  写入: {write}")
        
        # 写入
        start = time.time()
        try:
            write_result = await orch.process_request(
                query=f"记住: {write}",
                namespace=namespace,
                agent_id=agent_id,
            )
            write_latency = (time.time() - start) * 1000
            write_success = write_result.get("success", False)
            print(f"  → 写入: {'✓' if write_success else '✗'} ({write_latency:.0f}ms)")
        except Exception as e:
            print(f"  → 写入: ✗ 错误: {e}")
            results.append({
                "name": name,
                "status": "FAILED_WRITE",
                "error": str(e),
            })
            continue
        
        # 等待写入完成
        await asyncio.sleep(0.3)
        
        # 召回
        print(f"  召回: {recall}")
        start = time.time()
        try:
            recall_result = await orch.process_request(
                query=recall,
                namespace=namespace,
                agent_id=agent_id,
            )
            recall_latency = (time.time() - start) * 1000
            content = recall_result.get("content", "")[:200]
            route = recall_result.get("route", "unknown")
            memory_count = recall_result.get("memory_count", 0)
            
            # 验证
            found = expected in content if expected else True
            status = "PASSED" if found else "FAILED_EXPECTED"
            
            print(f"  → 召回: ✓ ({recall_latency:.0f}ms)")
            print(f"    结果数: {memory_count}, 路由: {route}")
            print(f"    内容: {content[:100]}...")
            print(f"    期望 '{expected}': {'✓' if found else '✗'}")
            
            results.append({
                "name": name,
                "status": status,
                "write": {"success": write_success, "latency_ms": write_latency},
                "recall": {
                    "success": True,
                    "latency_ms": recall_latency,
                    "memory_count": memory_count,
                    "route": route,
                    "content": content,
                },
                "expected_found": found,
            })
            
        except Exception as e:
            print(f"  → 召回: ✗ 错误: {e}")
            results.append({
                "name": name,
                "status": "FAILED_RECALL",
                "error": str(e),
            })
    
    # 生成报告
    print("\n" + "=" * 60)
    print("测试报告")
    print("=" * 60)
    
    total = len(results)
    passed = sum(1 for r in results if r.get("status") == "PASSED")
    failed = total - passed
    
    print(f"\n总计: {total} | 通过: {passed} | 失败: {failed}")
    print(f"通过率: {passed/total*100:.1f}%")
    
    # 性能统计
    write_latencies = [r["write"]["latency_ms"] for r in results if "write" in r]
    recall_latencies = [r["recall"]["latency_ms"] for r in results if "recall" in r]
    
    if write_latencies:
        print(f"\n写入延迟:")
        print(f"  平均: {sum(write_latencies)/len(write_latencies):.1f}ms")
        print(f"  P50:  {sorted(write_latencies)[len(write_latencies)//2]:.1f}ms")
    
    if recall_latencies:
        print(f"\n召回延迟:")
        print(f"  平均: {sum(recall_latencies)/len(recall_latencies):.1f}ms")
        print(f"  P50:  {sorted(recall_latencies)[len(recall_latencies)//2]:.1f}ms")
    
    # 路由分布
    routes = {}
    for r in results:
        if "recall" in r:
            route = r["recall"].get("route", "unknown")
            routes[route] = routes.get(route, 0) + 1
    
    if routes:
        print(f"\n路由分布: {routes}")
    
    # 失败���情
    if failed > 0:
        print("\n失败用例:")
        for r in results:
            if r.get("status") != "PASSED":
                print(f"  - {r['name']}: {r.get('status')}")
                if r.get("error"):
                    print(f"    错误: {r['error']}")
    
    print("\n" + "=" * 60)
    
    return results


if __name__ == "__main__":
    asyncio.run(run_tests())