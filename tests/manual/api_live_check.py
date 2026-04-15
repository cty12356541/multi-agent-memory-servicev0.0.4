"""
v0.0.3 实际API测试脚本

如果后端正在运行，进行真实的API测试
"""

import asyncio
import time
import json
from typing import Dict, Any

try:
    import httpx
    HTTPX_AVAILABLE = True
except ImportError:
    HTTPX_AVAILABLE = False
    print("httpx not available, skipping API tests")


class APITester:
    """API测试器"""

    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url
        self.client = None

    async def __aenter__(self):
        if HTTPX_AVAILABLE:
            self.client = httpx.AsyncClient(timeout=30.0)
        return self

    async def __aexit__(self, *args):
        if self.client:
            await self.client.aclose()

    async def test_root_endpoint(self):
        """测试根端点"""
        print("\n[测试] 根端点 GET /")
        try:
            response = await self.client.get(f"{self.base_url}/")
            print(f"状态码: {response.status_code}")
            data = response.json()
            print(f"服务名称: {data.get('service')}")
            print(f"版本: {data.get('version')}")
            print(f"状态: {data.get('status')}")
            print(f"功能: {data.get('features', [])}")
            return True
        except Exception as e:
            print(f"错误: {e}")
            return False

    async def test_health_check(self):
        """测试健康检查"""
        print("\n[测试] 健康检查 GET /health")
        try:
            response = await self.client.get(f"{self.base_url}/health")
            print(f"状态码: {response.status_code}")
            if response.status_code == 200:
                data = response.json()
                print(f"健康状态: {data.get('status')}")
                print(f"组件: {list(data.get('components', {}).keys())}")
                return True
            else:
                print(f"响应: {response.text}")
                return False
        except Exception as e:
            print(f"错误: {e}")
            return False

    async def test_memory_query_simple(self):
        """测试简单记忆查询（极速通道）"""
        print("\n[测试] 简单记忆查询 POST /api/v1/memory")
        try:
            start = time.time()

            payload = {
                "query": "Redis有什么用?",
                "namespace": "test/default",
                "agent_id": "test_agent"
            }

            response = await self.client.post(
                f"{self.base_url}/api/v1/memory",
                json=payload
            )

            latency = (time.time() - start) * 1000

            print(f"状态码: {response.status_code}")
            print(f"延迟: {latency:.0f}ms")

            if response.status_code == 200:
                data = response.json()
                print(f"成功: {data.get('success')}")
                print(f"内容: {data.get('content', '')[:100]}...")
                print(f"记忆数量: {data.get('memory_count')}")
                print(f"路由: {data.get('route')}")
                print(f"方法: {data.get('method')}")
                print(f"Trace ID: {data.get('trace_id')}")
                return True
            else:
                print(f"响应: {response.text}")
                return False

        except Exception as e:
            print(f"错误: {e}")
            return False

    async def test_memory_query_complex(self):
        """测试复杂记忆查询（标准通道）"""
        print("\n[测试] 复杂记忆查询 POST /api/v1/memory")
        try:
            start = time.time()

            payload = {
                "query": "请总结用户最近的操作，并分析他们的使用模式。",
                "namespace": "test/default",
                "agent_id": "test_agent"
            }

            response = await self.client.post(
                f"{self.base_url}/api/v1/memory",
                json=payload
            )

            latency = (time.time() - start) * 1000

            print(f"状态码: {response.status_code}")
            print(f"延迟: {latency:.0f}ms")

            if response.status_code == 200:
                data = response.json()
                print(f"成功: {data.get('success')}")
                print(f"内容: {data.get('content', '')[:100]}...")
                print(f"记忆数量: {data.get('memory_count')}")
                print(f"路由: {data.get('route')}")
                print(f"方法: {data.get('method')}")
                return True
            else:
                print(f"响应: {response.text}")
                return False

        except Exception as e:
            print(f"错误: {e}")
            return False

    async def test_memory_write(self):
        """测试记忆写入"""
        print("\n[测试] 记忆写入 POST /api/v1/memory/write")
        try:
            start = time.time()

            payload = {
                "content": "测试写入: 用户完成了性能测试",
                "namespace": "test/default",
                "agent_id": "test_agent"
            }

            response = await self.client.post(
                f"{self.base_url}/api/v1/memory/write",
                json=payload
            )

            latency = (time.time() - start) * 1000

            print(f"状态码: {response.status_code}")
            print(f"延迟: {latency:.0f}ms")

            if response.status_code == 200:
                data = response.json()
                print(f"成功: {data.get('success')}")
                print(f"内容: {data.get('content')}")
                print(f"Block ID: {data.get('block_id')}")
                return True
            else:
                print(f"响应: {response.text}")
                return False

        except Exception as e:
            print(f"错误: {e}")
            return False

    async def run_all_tests(self):
        """运行所有测试"""
        print("=" * 60)
        print("v0.0.3 实际API测试")
        print("=" * 60)

        # 基础测试
        root_ok = await self.test_root_endpoint()
        health_ok = await self.test_health_check()

        if not (root_ok and health_ok):
            print("\n❌ 基础测试失败，无法继续API测试")
            return

        print("\n✅ 基础测试通过，开始功能测试")

        # 功能测试
        results = []

        # 简单查询测试
        simple_ok = await self.test_memory_query_simple()
        results.append(("简单查询", simple_ok))

        # 等待一下
        await asyncio.sleep(1)

        # 复杂查询测试
        complex_ok = await self.test_memory_query_complex()
        results.append(("复杂查询", complex_ok))

        # 等待一下
        await asyncio.sleep(1)

        # 写入测试
        write_ok = await self.test_memory_write()
        results.append(("记忆写入", write_ok))

        # 总结
        print("\n" + "=" * 60)
        print("API测试总结")
        print("=" * 60)

        for test_name, result in results:
            status = "✅ 通过" if result else "❌ 失败"
            print(f"{test_name}: {status}")

        all_passed = all(result for _, result in results)

        if all_passed:
            print("\n🎉 所有测试通过！v0.0.3 API功能正常！")
        else:
            print("\n⚠️ 部分测试失败，请检查后端服务状态")


async def main():
    """主函数"""
    if not HTTPX_AVAILABLE:
        print("❌ httpx 未安装，跳过API测试")
        print("安装命令: pip install httpx")
        return

    try:
        async with APITester() as tester:
            await tester.run_all_tests()
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        print("\n请确保:")
        print("1. 后端服务正在运行 (端口8000)")
        print("2. 已安装 httpx: pip install httpx")
        print("3. API端点配置正确")


if __name__ == "__main__":
    asyncio.run(main())
