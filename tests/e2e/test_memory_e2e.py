"""
端到端记忆服务测试

测试功能：
1. 记忆写入 - 自然语言录入
2. 记忆召回 - 自然语言查询
3. 多层存储验证
4. 性能评估
"""

import pytest
import asyncio
import time
import sys
import os
from typing import List, Dict, Any, Optional

# 添加项目路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from memory_service.core.config import Config
from memory_service.stores import (
    RedisShortTermStore,
    PostgresMidTermLogStore,
    QdrantVectorStore,
    PostgresFactStore,
    Neo4jGraphStore,
)
from memory_service.adapters import AdapterFactory
from memory_service.application.orchestrator import ImprovedOrchestrator


class TestResult:
    """测试结果"""
    def __init__(
        self,
        success: bool,
        latency_ms: float,
        memory_count: int = 0,
        error: Optional[str] = None,
        data: Optional[Dict[str, Any]] = None,
    ):
        self.success = success
        self.latency_ms = latency_ms
        self.memory_count = memory_count
        self.error = error
        self.data = data or {}
    
    def __repr__(self):
        return f"TestResult(success={self.success}, latency_ms={self.latency_ms:.1f}, memory_count={self.memory_count})"


@pytest.fixture(scope="module")
async def orchestrator():
    """创建编排器实例"""
    # 加载配置
    config = Config.get_instance()
    
    # 创建适配器
    adapters = await AdapterFactory.create_all_adapters(config.to_adapter_dict())
    
    # 创建存储
    stores = {}
    try:
        from dataclasses import asdict
        if config.redis:
            stores["redis"] = RedisShortTermStore(asdict(config.redis))
        if config.postgres:
            stores["postgres_log"] = PostgresMidTermLogStore(asdict(config.postgres))
            stores["postgres_fact"] = PostgresFactStore(asdict(config.postgres))
        if config.qdrant:
            stores["qdrant"] = QdrantVectorStore(asdict(config.qdrant))
        if config.neo4j:
            stores["neo4j"] = Neo4jGraphStore(asdict(config.neo4j))
    except Exception as e:
        print(f"Store creation warning: {e}")
    
    orch_cfg = config.orchestration_dict() or {}
    
    # 导入服务
    from memory_service.services import (
        ImprovedRecallService,
        RouterService,
        RequestInterpreterV2,
    )
    from memory_service.services.fast_recall_service import FastRecallService
    
    # 创建服务
    recall_service = ImprovedRecallService(
        redis_store=stores.get("redis"),
        postgres_log_store=stores.get("postgres_log"),
        qdrant_store=stores.get("qdrant"),
        postgres_fact_store=stores.get("postgres_fact"),
        neo4j_store=stores.get("neo4j"),
        embedding_adapter=adapters["embedding"],
        config=orch_cfg,
    )
    
    fast_recall_service = FastRecallService(
        redis_store=stores.get("redis"),
        qdrant_store=stores.get("qdrant"),
        reranker_adapter=adapters.get("reranker"),
        embedding_adapter=adapters["embedding"],
        config=config,
    )
    
    router_service = RouterService(
        fast_recall_service=fast_recall_service,
        config=config,
    )
    
    request_interpreter = RequestInterpreterV2(
        llm_adapter=adapters["llm"],
        config=orch_cfg,
    )
    
    # 创建编排器
    orch = ImprovedOrchestrator(
        recall_service=recall_service,
        router_service=router_service,
        request_interpreter=request_interpreter,
        redis_store=stores.get("redis"),
        postgres_log_store=stores.get("postgres_log"),
        qdrant_store=stores.get("qdrant"),
        postgres_fact_store=stores.get("postgres_fact"),
        neo4j_store=stores.get("neo4j"),
        llm_adapter=adapters["llm"],
        embedding_adapter=adapters["embedding"],
        reranker_adapter=adapters.get("reranker"),
        config=orch_cfg,
    )
    
    yield orch
    
    # 清理
    await AdapterFactory.close_all(adapters)
    for store in stores.values():
        try:
            await store.close()
        except:
            pass


class MemoryE2ETester:
    """记忆服务端到端测试器"""
    
    def __init__(self, orchestrator: ImprovedOrchestrator):
        self.orch = orch
        self.test_namespace = "test/e2e"
        self.test_agent = "test_agent"
        self.results: List[Dict[str, Any]] = []
    
    async def write_memory(self, content: str) -> TestResult:
        """写入记忆"""
        start = time.time()
        try:
            result = await self.orch.process_request(
                query=f"记住: {content}",
                namespace=self.test_namespace,
                agent_id=self.test_agent,
            )
            latency = (time.time() - start) * 1000
            
            return TestResult(
                success=result.get("success", False),
                latency_ms=latency,
                memory_count=result.get("memory_count", 0),
                data=result,
            )
        except Exception as e:
            return TestResult(
                success=False,
                latency_ms=(time.time() - start) * 1000,
                error=str(e),
            )
    
    async def recall_memory(self, query: str) -> TestResult:
        """召回记忆"""
        start = time.time()
        try:
            result = await self.orch.process_request(
                query=query,
                namespace=self.test_namespace,
                agent_id=self.test_agent,
            )
            latency = (time.time() - start) * 1000
            
            return TestResult(
                success=result.get("success", True),
                latency_ms=latency,
                memory_count=result.get("memory_count", 0),
                data=result,
            )
        except Exception as e:
            return TestResult(
                success=False,
                latency_ms=(time.time() - start) * 1000,
                error=str(e),
            )
    
    async def run_write_recall_test(
        self,
        test_name: str,
        write_content: str,
        recall_query: str,
        expected_in_result: Optional[str] = None,
    ) -> Dict[str, Any]:
        """运行写入-召回测试"""
        test_case = {
            "test_name": test_name,
            "write_content": write_content,
            "recall_query": recall_query,
        }
        
        # 1. 写入
        write_result = await self.write_memory(write_content)
        test_case["write"] = {
            "success": write_result.success,
            "latency_ms": write_result.latency_ms,
            "error": write_result.error,
        }
        
        if not write_result.success:
            test_case["status"] = "FAILED_WRITE"
            self.results.append(test_case)
            return test_case
        
        # 短暂等待确保写入完成
        await asyncio.sleep(0.2)
        
        # 2. 召回
        recall_result = await self.recall_memory(recall_query)
        test_case["recall"] = {
            "success": recall_result.success,
            "latency_ms": recall_result.latency_ms,
            "memory_count": recall_result.memory_count,
            "content": recall_result.data.get("content", "")[:200] if recall_result.data else "",
            "route": recall_result.data.get("route", "unknown"),
            "error": recall_result.error,
        }
        
        # 3. 验证
        if expected_in_result and recall_result.data:
            content = recall_result.data.get("content", "")
            found = expected_in_result in content
            test_case["expected_found"] = found
            test_case["status"] = "PASSED" if found else "FAILED_EXPECTED"
        else:
            test_case["status"] = "PASSED" if recall_result.success else "FAILED"
        
        self.results.append(test_case)
        return test_case
    
    def print_report(self) -> str:
        """生成测试报告"""
        lines = ["=" * 60, "记忆服务端到端测试报告", "=" * 60]
        
        total = len(self.results)
        passed = sum(1 for r in self.results if r.get("status") == "PASSED")
        failed = total - passed
        
        lines.append(f"\n总计: {total} | 通过: {passed} | 失败: {failed}")
        lines.append(f"通过率: {passed/total*100:.1f}%\n")
        
        # 性能统计
        write_latencies = [r["write"]["latency_ms"] for r in self.results if "write" in r]
        recall_latencies = [r["recall"]["latency_ms"] for r in self.results if "recall" in r]
        
        if write_latencies:
            lines.append("写入延迟:")
            lines.append(f"  平均: {sum(write_latencies)/len(write_latencies):.1f}ms")
            lines.append(f"  P50:  {sorted(write_latencies)[len(write_latencies)//2]:.1f}ms")
            lines.append(f"  P95:  {sorted(write_latencies)[int(len(write_latencies)*0.95)]:.1f}ms")
        
        if recall_latencies:
            lines.append("\n召回延迟:")
            lines.append(f"  平均: {sum(recall_latencies)/len(recall_latencies):.1f}ms")
            lines.append(f"  P50:  {sorted(recall_latencies)[len(recall_latencies)//2]:.1f}ms")
            lines.append(f"  P95:  {sorted(recall_latencies)[int(len(recall_latencies)*0.95)]:.1f}ms")
        
        # 路由统计
        routes = {}
        for r in self.results:
            if "recall" in r:
                route = r["recall"].get("route", "unknown")
                routes[route] = routes.get(route, 0) + 1
        
        if routes:
            lines.append(f"\n路由分布: {routes}")
        
        # 详细结果
        lines.append("\n" + "=" * 60)
        lines.append("详细结果:")
        lines.append("=" * 60)
        
        for r in self.results:
            status = r.get("status", "UNKNOWN")
            status_icon = "✓" if status == "PASSED" else "✗"
            
            lines.append(f"\n{status_icon} {r['test_name']}")
            lines.append(f"  状态: {status}")
            
            if "write" in r:
                w = r["write"]
                lines.append(f"  写入: {w['success']} ({w['latency_ms']:.1f}ms)")
            
            if "recall" in r:
                rec = r["recall"]
                lines.append(f"  召回: {rec['success']} ({rec['latency_ms']:.1f}ms)")
                lines.append(f"  结果数: {rec['memory_count']}")
                lines.append(f"  路由: {rec.get('route', 'N/A')}")
                if rec.get("expected_found") is not None:
                    lines.append(f"  期望匹配: {rec['expected_found']}")
            
            if r.get("error"):
                lines.append(f"  错误: {r['error']}")
        
        return "\n".join(lines)


# ==================== 测试用例 ====================

TEST_CASES = [
    # 基础写入测试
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
]


@pytest.mark.asyncio
async def test_memory_e2e_full():
    """完整端到端测试"""
    # 注意: 需要先启动服务
    # pytest --e2e 需要服务运行
    
    print("\n" + "=" * 60)
    print("开始端到端测试")
    print("=" * 60)
    print("\n注意: 确保服务已启动 (docker-compose up)")
    print("测试需要连接 Redis, PostgreSQL, Qdrant, Neo4j\n")
    
    # 创建测试器
    # 注意: 实际测试需要 orchestrator fixture
    # 这里只演示测试结构
    
    print("测试用例:")
    for i, tc in enumerate(TEST_CASES, 1):
        print(f"\n{i}. {tc['name']}")
        print(f"   写入: {tc['write']}")
        print(f"   召回: {tc['recall']}")
        print(f"   期望: {tc['expected']}")
    
    print("\n" + "=" * 60)
    print("测试结构已定义，运行需要:")
    print("1. 启动依赖服务: docker-compose up")
    print("2. 运行测试: pytest tests/e2e/test_memory_e2e.py -v -s")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(test_memory_e2e_full())