"""
记忆服务 E2E 测试 - HTTP API 方式

通过 HTTP API 调用服务
"""

import asyncio
import time
import sys
import os
import json
import httpx
from typing import List, Dict, Any

# 硬编码路径
project_root = r"D:\公司项目\multi-agent-memory-servicev0.0.3"
src_dir = os.path.join(project_root, "src")

if src_dir not in sys.path:
    sys.path.insert(0, src_dir)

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
    base_url = "http://localhost:8004"
    namespace = "test/e2e"
    agent_id = "test_runner"
    
    print("\n" + "=" * 60)
    print("Memory Service E2E Test - HTTP API Mode")
    print("=" * 60)
    
    # Check service health
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{base_url}/health", timeout=5.0)
            if resp.status_code == 200:
                print("[OK] Service is running")
            else:
                print(f"[WARN] Service returned {resp.status_code}")
    except Exception as e:
        print(f"[ERR] Cannot connect to service: {e}")
        print("\nPlease start services:")
        print("  docker-compose up -d")
        print("  python -m uvicorn memory_service.main:app --reload")
        return
    
    results: List[Dict[str, Any]] = []
    
    # 测试 Token (简化 - 使用默认)
    # 实际使用时应从配置获取
    headers = {
        "Content-Type": "application/json",
    }
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        for i, tc in enumerate(TEST_CASES, 1):
            name = tc["name"]
            write = tc["write"]
            recall = tc["recall"]
            expected = tc.get("expected", "")
            
            print(f"\n[{i}/{len(TEST_CASES)}] {name}")
            print(f"  Write: {write}")
            
            # 1. 写入 - 使用 /api/v1/memory/write
            start = time.time()
            try:
                write_payload = {
                    "namespace": namespace,
                    "agent_id": agent_id,
                    "content": write,
                }
                write_resp = await client.post(
                    f"{base_url}/api/v1/memory/write",
                    json=write_payload,
                    headers=headers,
                )
                write_latency = (time.time() - start) * 1000
                
                if write_resp.status_code == 200:
                    write_data = write_resp.json()
                    write_success = write_data.get("success", False)
                    print(f"  Write: OK ({write_latency:.0f}ms)")
                else:
                    print(f"  Write: FAIL ({write_resp.status_code}) - {write_resp.text[:100]}")
                    write_success = False
                    
                if not write_success:
                    results.append({
                        "name": name,
                        "status": "FAILED_WRITE",
                        "error": write_resp.text[:100],
                    })
                    continue
                    
            except Exception as e:
                print(f"  Write: FAIL - {e}")
                results.append({
                    "name": name,
                    "status": "FAILED_WRITE", 
                    "error": str(e),
                })
                continue
            
            # 等待写入完成
            await asyncio.sleep(0.3)
            
            # 2. 召回 - 使用 /api/v1/memory
            print(f"  Recall: {recall}")
            start = time.time()
            try:
                recall_payload = {
                    "namespace": namespace,
                    "agent_id": agent_id,
                    "query": recall,
                }
                recall_resp = await client.post(
                    f"{base_url}/api/v1/memory",
                    json=recall_payload,
                    headers=headers,
                )
                recall_latency = (time.time() - start) * 1000
                
                if recall_resp.status_code == 200:
                    recall_data = recall_resp.json()
                    content = recall_data.get("content", "")
                    route = recall_data.get("route", "unknown")
                    memory_count = recall_data.get("memory_count", 0)
                    
                    # 验证
                    found = expected in content if expected else True
                    status = "PASSED" if found else "FAILED_EXPECTED"
                    
                    print(f"  Recall: OK ({recall_latency:.0f}ms)")
                    print(f"    Count: {memory_count}, Route: {route}")
                    print(f"    Content: {content[:100]}...")
                    print(f"    Expected '{expected}': {found}")
                    
                    results.append({
                        "name": name,
                        "status": status,
                        "write": {"success": True, "latency_ms": write_latency},
                        "recall": {
                            "success": True,
                            "latency_ms": recall_latency,
                            "memory_count": memory_count,
                            "route": route,
                            "content": content,
                        },
                        "expected_found": found,
                    })
                else:
                    print(f"  Recall: FAIL ({recall_resp.status_code})")
                    results.append({
                        "name": name,
                        "status": "FAILED_RECALL",
                        "error": recall_resp.text[:100],
                    })
                    
            except Exception as e:
                print(f"  Recall: FAIL - {e}")
                results.append({
                    "name": name,
                    "status": "FAILED_RECALL",
                    "error": str(e),
                })
    
    # 生成报告
    print("\n" + "=" * 60)
    print("Test Report")
    print("=" * 60)
    
    total = len(results)
    passed = sum(1 for r in results if r.get("status") == "PASSED")
    failed = total - passed
    
    print(f"\nTotal: {total} | Passed: {passed} | Failed: {failed}")
    print(f"Pass Rate: {passed/total*100:.1f}%")
    
    # 性能统计
    write_latencies = [r["write"]["latency_ms"] for r in results if "write" in r]
    recall_latencies = [r["recall"]["latency_ms"] for r in results if "recall" in r]
    
    if write_latencies:
        print(f"\nWrite Latency:")
        print(f"  Avg: {sum(write_latencies)/len(write_latencies):.1f}ms")
        print(f"  P50: {sorted(write_latencies)[len(write_latencies)//2]:.1f}ms")
    
    if recall_latencies:
        print(f"\nRecall Latency:")
        print(f"  Avg: {sum(recall_latencies)/len(recall_latencies):.1f}ms")
        print(f"  P50: {sorted(recall_latencies)[len(recall_latencies)//2]:.1f}ms")
    
    # 路由分布
    routes = {}
    for r in results:
        if "recall" in r:
            route = r["recall"].get("route", "unknown")
            routes[route] = routes.get(route, 0) + 1
    
    if routes:
        print(f"\nRoute Distribution: {routes}")
    
    # 失败详情
    if failed > 0:
        print("\nFailed Cases:")
        for r in results:
            if r.get("status") != "PASSED":
                print(f"  - {r['name']}: {r.get('status')}")
    
    print("\n" + "=" * 60)
    
    return results


if __name__ == "__main__":
    asyncio.run(run_tests())