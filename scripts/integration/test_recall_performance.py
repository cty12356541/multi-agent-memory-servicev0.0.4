#!/usr/bin/env python3
"""
性能测试脚本：测试记忆召回性能优化效果

使用方法:
    python scripts/integration/test_recall_performance.py --component redis
    python scripts/integration/test_recall_performance.py --component qdrant
    python scripts/integration/test_recall_performance.py --full-recall
    python scripts/integration/test_recall_performance.py --stress --iterations 100
"""

import argparse
import asyncio
import time
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def test_redis_connection():
    """测试 Redis 连接性能"""
    print("=" * 60)
    print("测试 Redis 连接性能")
    print("=" * 60)

    import redis.asyncio as redis

    async def run_test():
        times = []
        client = None

        for i in range(10):
            start = time.time()
            try:
                if client is None:
                    client = redis.Redis(host='localhost', port=6379, db=0, decode_responses=True)
                await client.ping()
                elapsed = (time.time() - start) * 1000
                times.append(elapsed)
                print(f"  连接 {i+1}: {elapsed:.2f}ms")
            except Exception as e:
                print(f"  连接 {i+1} 失败: {e}")
                elapsed = (time.time() - start) * 1000
                times.append(elapsed)

        if times:
            avg = sum(times) / len(times)
            min_t = min(times)
            max_t = max(times)
            print(f"\n结果:")
            print(f"  平均: {avg:.2f}ms")
            print(f"  最小: {min_t:.2f}ms")
            print(f"  最大: {max_t:.2f}ms")

            if avg < 10:
                print(f"  状态: ✅ 通过 (< 10ms)")
            else:
                print(f"  状态: ❌ 未达标 (>= 10ms)")

    asyncio.run(run_test())


def test_qdrant_connection():
    """测试 Qdrant 连接性能"""
    print("=" * 60)
    print("测试 Qdrant 连接性能")
    print("=" * 60)

    import requests

    times = []

    for i in range(5):
        start = time.time()
        try:
            response = requests.get("http://localhost:6333/", timeout=10)
            elapsed = (time.time() - start) * 1000
            times.append(elapsed)
            print(f"  连接 {i+1}: {elapsed:.2f}ms (状态: {response.status_code})")
        except Exception as e:
            elapsed = (time.time() - start) * 1000
            times.append(elapsed)
            print(f"  连接 {i+1} 失败: {e}")

    if times:
        avg = sum(times) / len(times)
        min_t = min(times)
        max_t = max(times)
        print(f"\n结果:")
        print(f"  平均: {avg:.2f}ms")
        print(f"  最小: {min_t:.2f}ms")
        print(f"  最大: {max_t:.2f}ms")

        if avg < 50:
            print(f"  状态: ✅ 通过 (< 50ms)")
        else:
            print(f"  状态: ❌ 未达标 (>= 50ms)")


def test_full_recall():
    """测试完整召回流程性能"""
    print("=" * 60)
    print("测试完整召回流程性能")
    print("=" * 60)

    from app.core.config import get_config
    from app.services.recall_service import RecallService
    from app.domain.request_context import RequestContext

    async def run_test():
        config = get_config()
        recall_service = RecallService()

        from app.domain.request_context import TokenPermission

        ctx = RequestContext(
            tenant_id="test_tenant",
            workspace_id="test_workspace",
            agent_name="test_agent",
            token_permission=TokenPermission.READ_WRITE,
            user_id="test_user",
        )

        from app.domain.plans import RecallStep, RecallLayer

        steps = [
            RecallStep(
                layers=[RecallLayer.SHORT_TERM, RecallLayer.MID_TERM, RecallLayer.LONG_TERM_VECTOR],
                top_k=10,
                filters={},
            )
        ]

        print("\n执行召回测试...")
        start = time.time()
        try:
            results = await recall_service.recall(ctx, steps, query_text="测试查询")
            elapsed = (time.time() - start) * 1000
            print(f"  耗时: {elapsed:.2f}ms")
            print(f"  召回结果数: {len(results)}")

            if elapsed < 1000:
                print(f"  状态: ✅ 通过 (< 1000ms)")
            else:
                print(f"  状态: ❌ 未达标 (>= 1000ms)")
        except Exception as e:
            elapsed = (time.time() - start) * 1000
            print(f"  召回失败: {e}")
            print(f"  耗时: {elapsed:.2f}ms")

    asyncio.run(run_test())


def test_stress(iterations: int):
    """压力测试"""
    print("=" * 60)
    print(f"压力测试: 连续 {iterations} 次召回")
    print("=" * 60)

    from app.core.config import get_config
    from app.services.recall_service import RecallService
    from app.domain.request_context import RequestContext
    from app.domain.plans import RecallStep, RecallLayer

    async def run_test():
        config = get_config()
        recall_service = RecallService()

        from app.domain.request_context import TokenPermission

        ctx = RequestContext(
            tenant_id="test_tenant",
            workspace_id="test_workspace",
            agent_name="test_agent",
            token_permission=TokenPermission.READ_WRITE,
            user_id="test_user",
        )

        steps = [
            RecallStep(
                layers=[RecallLayer.SHORT_TERM, RecallLayer.MID_TERM, RecallLayer.LONG_TERM_VECTOR],
                top_k=10,
                filters={},
            )
        ]

        times = []
        errors = 0

        for i in range(iterations):
            start = time.time()
            try:
                results = await recall_service.recall(ctx, steps, query_text=f"测试查询 {i}")
                elapsed = (time.time() - start) * 1000
                times.append(elapsed)
                if (i + 1) % 10 == 0:
                    avg = sum(times[-10:]) / min(10, len(times))
                    print(f"  进度: {i+1}/{iterations}, 最近10次平均: {avg:.2f}ms")
            except Exception as e:
                errors += 1
                elapsed = (time.time() - start) * 1000
                times.append(elapsed)
                print(f"  错误 {i+1}: {e}")

        if times:
            avg = sum(times) / len(times)
            min_t = min(times)
            max_t = max(times)
            p50 = sorted(times)[len(times) // 2]
            p95 = sorted(times)[int(len(times) * 0.95)] if len(times) > 1 else times[0]

            print(f"\n结果统计:")
            print(f"  总请求: {iterations}")
            print(f"  成功: {iterations - errors}")
            print(f"  失败: {errors}")
            print(f"  平均: {avg:.2f}ms")
            print(f"  最小: {min_t:.2f}ms")
            print(f"  最大: {max_t:.2f}ms")
            print(f"  P50: {p50:.2f}ms")
            print(f"  P95: {p95:.2f}ms")

            if avg < 500 and errors == 0:
                print(f"  状态: ✅ 通过")
            else:
                print(f"  状态: ❌ 未达标")

    asyncio.run(run_test())


def main():
    parser = argparse.ArgumentParser(description="记忆召回性能测试")
    parser.add_argument("--component", choices=["redis", "qdrant"], help="测试特定组件")
    parser.add_argument("--full-recall", action="store_true", help="测试完整召回流程")
    parser.add_argument("--stress", action="store_true", help="压力测试")
    parser.add_argument("--iterations", type=int, default=100, help="压力测试迭代次数")

    args = parser.parse_args()

    if args.component == "redis":
        test_redis_connection()
    elif args.component == "qdrant":
        test_qdrant_connection()
    elif args.full_recall:
        test_full_recall()
    elif args.stress:
        test_stress(args.iterations)
    else:
        parser.print_help()
        print("\n" + "=" * 60)
        print("运行示例:")
        print("  python scripts/integration/test_recall_performance.py --component redis")
        print("  python scripts/integration/test_recall_performance.py --component qdrant")
        print("  python scripts/integration/test_recall_performance.py --full-recall")
        print("  python scripts/integration/test_recall_performance.py --stress --iterations 100")


if __name__ == "__main__":
    main()
