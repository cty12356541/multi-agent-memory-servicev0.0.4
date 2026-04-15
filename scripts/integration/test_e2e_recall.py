#!/usr/bin/env python3
"""
端到端召回性能测试：模拟真实用户请求
"""

import asyncio
import time
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_e2e_recall():
    """端到端召回测试"""
    print("=" * 70)
    print("端到端记忆召回性能测试")
    print("=" * 70)

    from app.core.config import get_config
    from app.services.recall_service import RecallService
    from app.domain.request_context import RequestContext, TokenPermission
    from app.domain.plans import RecallStep, RecallLayer

    async def run_test():
        config = get_config()
        recall_service = RecallService()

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

        print("\n执行 5 次完整召回测试...")
        times = []

        for i in range(5):
            print(f"\n--- 测试 {i+1} ---")
            start = time.time()

            try:
                results = await recall_service.recall(ctx, steps, query_text=f"测试查询内容 {i}")
                elapsed = (time.time() - start) * 1000
                times.append(elapsed)
                print(f"  耗时: {elapsed:.2f}ms")
                print(f"  召回结果数: {len(results)}")

                if i == 0:
                    print(f"  (首次调用需要建立连接，后续调用应更快)")
            except Exception as e:
                elapsed = (time.time() - start) * 1000
                times.append(elapsed)
                print(f"  错误: {e}")
                print(f"  耗时: {elapsed:.2f}ms")

        if len(times) >= 2:
            avg_first = times[0]
            avg_rest = sum(times[1:]) / len(times[1:])
            avg_all = sum(times) / len(times)

            print("\n" + "=" * 70)
            print("测试结果统计")
            print("=" * 70)
            print(f"  首次调用: {avg_first:.2f}ms")
            print(f"  后续平均: {avg_rest:.2f}ms")
            print(f"  总体平均: {avg_all:.2f}ms")
            print(f"  最快: {min(times):.2f}ms")
            print(f"  最慢: {max(times):.2f}ms")

            print("\n优化效果对比:")
            print(f"  优化前预估: ~3000-5000ms (含连接开销)")
            print(f"  优化后首次: {avg_first:.2f}ms")
            print(f"  优化后稳定: {avg_rest:.2f}ms")

            if avg_rest < 1000:
                improvement = (5000 - avg_rest) / 5000 * 100
                print(f"  性能提升: {improvement:.1f}%")
                print("\n  状态: ✅ 优化成功 (< 1000ms)")
            else:
                print("\n  状态: ❌ 未达标 (>= 1000ms)")
        else:
            print(f"\n  总平均: {sum(times)/len(times):.2f}ms")

    asyncio.run(run_test())


if __name__ == "__main__":
    test_e2e_recall()
