"""
Qwen并发能力测试脚本
测试Qwen模型在不同并发级别下的性能表现
"""
import asyncio
import aiohttp
import time
import json
from typing import List, Dict, Any
from dataclasses import dataclass
from collections import defaultdict
import os


@dataclass
class TestResult:
    """单次测试结果"""
    concurrency: int
    total_requests: int
    successful: int
    failed: int
    total_time: float
    avg_time: float
    min_time: float
    max_time: float
    requests_per_second: float
    errors: List[str]


async def make_llm_request(
    session: aiohttp.ClientSession,
    url: str,
    headers: Dict[str, str],
    payload: Dict[str, Any],
    request_id: int,
    timeout: float = 60.0
) -> Dict[str, Any]:
    """执行单次LLM请求"""
    start_time = time.time()
    
    try:
        async with session.post(url, json=payload, headers=headers, timeout=timeout) as resp:
            if resp.status != 200:
                error_text = await resp.text()
                return {
                    "request_id": request_id,
                    "success": False,
                    "error": f"HTTP {resp.status}: {error_text[:200]}",
                    "time": time.time() - start_time
                }
            
            # 流式读取响应
            first_token_time = None
            total_tokens = 0
            
            async for line in resp.content:
                line_text = line.decode("utf-8").strip()
                if not line_text or line_text == "data: [DONE]":
                    continue
                if line_text.startswith("data: "):
                    line_text = line_text[6:]
                try:
                    chunk_data = json.loads(line_text)
                    delta = chunk_data.get("choices", [{}])[0].get("delta", {})
                    content = delta.get("content", "") if isinstance(delta, dict) else ""
                    if content:
                        if first_token_time is None:
                            first_token_time = time.time()
                        total_tokens += len(content)
                except json.JSONDecodeError:
                    continue
            
            elapsed = time.time() - start_time
            return {
                "request_id": request_id,
                "success": True,
                "time": elapsed,
                "total_tokens": total_tokens,
                "ttft": (first_token_time - start_time) if first_token_time else elapsed
            }
    
    except asyncio.TimeoutError:
        return {
            "request_id": request_id,
            "success": False,
            "error": "Request timeout",
            "time": timeout
        }
    except Exception as e:
        return {
            "request_id": request_id,
            "success": False,
            "error": str(e)[:200],
            "time": time.time() - start_time
        }


async def test_concurrency_level(
    api_key: str,
    base_url: str,
    model: str,
    concurrency: int,
    total_requests: int = 20
) -> TestResult:
    """测试特定并发级别"""
    
    print(f"\n{'='*60}")
    print(f"测试并发级别: {concurrency}")
    print(f"总请求数: {total_requests}")
    print(f"{'='*60}")
    
    url = f"{base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    
    # 测试提示
    test_prompts = [
        "请用一句话介绍人工智能",
        "什么是机器学习？请简要说明",
        "深度学习的核心概念是什么？",
        "自然语言处理有哪些应用？",
        "请解释一下神经网络的基本原理"
    ]
    
    # 使用信号量控制并发
    semaphore = asyncio.Semaphore(concurrency)
    
    async def constrained_request(session, request_id: int) -> Dict[str, Any]:
        async with semaphore:
            prompt = test_prompts[request_id % len(test_prompts)]
            payload = {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 100,
                "stream": True,
                "temperature": 0.7
            }
            return await make_llm_request(session, url, headers, payload, request_id)
    
    # 创建共享session
    timeout = aiohttp.ClientTimeout(total=120.0)
    
    start_time = time.time()
    results = []
    
    async with aiohttp.ClientSession(timeout=timeout) as session:
        # 创建所有任务
        tasks = [constrained_request(session, i) for i in range(total_requests)]
        
        # 执行所有任务
        results = await asyncio.gather(*tasks)
    
    total_time = time.time() - start_time
    
    # 统计结果
    successful = [r for r in results if r["success"]]
    failed = [r for r in results if not r["success"]]
    
    times = [r["time"] for r in successful]
    
    # 收集错误信息
    error_counts = defaultdict(int)
    for r in failed:
        error_counts[r["error"]] += 1
    
    result = TestResult(
        concurrency=concurrency,
        total_requests=total_requests,
        successful=len(successful),
        failed=len(failed),
        total_time=total_time,
        avg_time=sum(times) / len(times) if times else 0,
        min_time=min(times) if times else 0,
        max_time=max(times) if times else 0,
        requests_per_second=len(successful) / total_time if total_time > 0 else 0,
        errors=[f"{err} ({count}次)" for err, count in error_counts.items()]
    )
    
    # 打印结果
    print(f"\n结果:")
    print(f"  成功: {result.successful}/{result.total_requests}")
    print(f"  失败: {result.failed}/{result.total_requests}")
    print(f"  总耗时: {result.total_time:.2f}秒")
    print(f"  吞吐量: {result.requests_per_second:.2f} 请求/秒")
    
    if successful:
        print(f"\n响应时间统计:")
        print(f"  平均: {result.avg_time:.2f}秒")
        print(f"  最快: {result.min_time:.2f}秒")
        print(f"  最慢: {result.max_time:.2f}秒")
    
    if failed:
        print(f"\n错误统计:")
        for error in result.errors[:5]:  # 只显示前5个错误
            print(f"  - {error}")
    
    return result


async def main():
    """主测试函数"""
    # 从环境变量或配置读取
    api_key = os.getenv("QWEN_API_KEY", "jinmings")
    base_url = os.getenv("QWEN_BASE_URL", "http://39.106.250.202:2521/v1")
    model = "Qwen3"
    
    print(f"\n{'='*70}")
    print(f"Qwen并发能力测试")
    print(f"{'='*70}")
    print(f"模型: {model}")
    print(f"API地址: {base_url}")
    print(f"{'='*70}")
    
    # 测试不同并发级别
    concurrency_levels = [1, 4, 8, 12, 16]
    results: List[TestResult] = []
    
    for concurrency in concurrency_levels:
        result = await test_concurrency_level(
            api_key=api_key,
            base_url=base_url,
            model=model,
            concurrency=concurrency,
            total_requests=max(20, concurrency * 2)  # 确保有足够的请求
        )
        results.append(result)
        
        # 等待一下再进行下一轮测试
        await asyncio.sleep(2)
    
    # 打印汇总报告
    print(f"\n\n{'='*70}")
    print(f"并发测试汇总报告")
    print(f"{'='*70}")
    print(f"\n{'并发数':<10} {'成功率':<12} {'平均响应':<12} {'吞吐量':<15} {'总耗时':<10}")
    print("-" * 70)
    
    for r in results:
        success_rate = (r.successful / r.total_requests * 100) if r.total_requests > 0 else 0
        print(f"{r.concurrency:<10} {success_rate:<11.1f}% {r.avg_time:<11.2f}s {r.requests_per_second:<14.2f} {r.total_time:<9.2f}s")
    
    # 分析最优并发数
    print(f"\n{'='*70}")
    print(f"最优并发数分析:")
    print(f"{'='*70}")
    
    # 找到吞吐量最高且成功率100%的并发级别
    valid_results = [r for r in results if r.successful == r.total_requests]
    
    if valid_results:
        best_throughput = max(valid_results, key=lambda x: x.requests_per_second)
        print(f"\n✓ 最高吞吐量 (成功率100%):")
        print(f"  并发数: {best_throughput.concurrency}")
        print(f"  吞吐量: {best_throughput.requests_per_second:.2f} 请求/秒")
        print(f"  平均响应: {best_throughput.avg_time:.2f}秒")
    
    # 找到平均响应时间最短的并发级别
    if valid_results:
        best_latency = min(valid_results, key=lambda x: x.avg_time)
        print(f"\n✓ 最短响应时间 (成功率100%):")
        print(f"  并发数: {best_latency.concurrency}")
        print(f"  平均响应: {best_latency.avg_time:.2f}秒")
        print(f"  吞吐量: {best_latency.requests_per_second:.2f} 请求/秒")
    
    # 检查是否有并发级别失败
    failed_levels = [r for r in results if r.failed > 0]
    if failed_levels:
        print(f"\n⚠ 出现失败的并发级别:")
        for r in failed_levels:
            print(f"  并发数 {r.concurrency}: {r.failed}/{r.total_requests} 失败")
            for error in r.errors[:3]:
                print(f"    - {error}")
    
    print(f"\n{'='*70}")
    print(f"推荐配置:")
    print(f"{'='*70}")
    
    if valid_results:
        # 推荐策略：选择吞吐量在前3名且成功率100%的并发级别
        sorted_by_throughput = sorted(valid_results, key=lambda x: x.requests_per_second, reverse=True)
        top_candidates = sorted_by_throughput[:min(3, len(sorted_by_throughput))]
        
        print(f"\n基于测试结果，推荐使用并发数: {top_candidates[0].concurrency}")
        print(f"\n理由:")
        print(f"  1. 成功率: 100% ({top_candidates[0].successful}/{top_candidates[0].total_requests})")
        print(f"  2. 吞吐量: {top_candidates[0].requests_per_second:.2f} 请求/秒")
        print(f"  3. 平均响应: {top_candidates[0].avg_time:.2f}秒")
        
        if len(top_candidates) > 1:
            print(f"\n其他可选并发数: {[r.concurrency for r in top_candidates[1:]]}")
    else:
        print(f"\n⚠ 警告: 所有并发级别都出现失败，请检查API配置和网络连接")
    
    print(f"\n{'='*70}\n")


if __name__ == "__main__":
    asyncio.run(main())
