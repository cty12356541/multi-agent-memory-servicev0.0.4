#!/usr/bin/env python3
"""
Performance Benchmark Runner for Multi-Agent Memory Service

执行完整的性能基准测试，包括：
- 内存写入性能测试
- 记忆检索性能测试
- 向量搜索性能测试
- 端到端流程性能测试

输出详细的性能测试报告。
"""

import sys
import json
import time
import asyncio
import logging
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any, Optional

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.performance_benchmarker import (
    PerformanceBenchmarker,
    BenchmarkMetrics,
    BenchmarkResult,
    create_benchmark_runner
)
from app.services.performance_monitor import (
    PerformanceMonitor,
    start_monitoring,
    stop_monitoring
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class MockMemoryObject:
    def __init__(self, content: str, obj_type: str = "fact"):
        self.content = content
        self.obj_type = obj_type
        self.importance = 0.5
        self.namespace = "test"


class MemoryStoreSimulator:
    def __init__(self):
        self._storage: List[MockMemoryObject] = []
        self._vector_index: Dict[int, List[float]] = {}

    async def write_memory(self, memory: MockMemoryObject) -> bool:
        await asyncio.sleep(0.001)
        self._storage.append(memory)
        idx = len(self._storage) - 1
        self._vector_index[idx] = [hash(m.content) % 100 / 100.0 for _ in range(128)]
        return True

    async def read_memory(self, memory_id: str) -> Optional[MockMemoryObject]:
        await asyncio.sleep(0.002)
        idx = int(memory_id) if memory_id.isdigit() else 0
        if 0 <= idx < len(self._storage):
            return self._storage[idx]
        return None

    async def search_memories(
        self,
        query: str,
        top_k: int = 10
    ) -> List[MockMemoryObject]:
        await asyncio.sleep(0.005)
        results = self._storage[:min(top_k, len(self._storage))]
        return results

    async def batch_write(self, memories: List[MockMemoryObject]) -> int:
        await asyncio.sleep(0.01)
        for mem in memories:
            self._storage.append(mem)
            idx = len(self._storage) - 1
            self._vector_index[idx] = [hash(m.content) % 100 / 100.0 for _ in range(128)]
        return len(memories)

    def count(self) -> int:
        return len(self._storage)


class VectorSearchSimulator:
    def __init__(self, dimension: int = 128):
        self.dimension = dimension
        self._vectors: Dict[str, List[float]] = {}

    async def insert_vector(
        self,
        id: str,
        vector: List[float],
        payload: Dict[str, Any]
    ) -> bool:
        await asyncio.sleep(0.001)
        self._vectors[id] = vector
        return True

    async def search(
        self,
        query_vector: List[float],
        top_k: int = 10
    ) -> List[Dict[str, Any]]:
        await asyncio.sleep(0.008)
        results = []
        for vid, vec in list(self._vectors.items())[:top_k]:
            similarity = sum(a * b for a, b in zip(query_vector, vec)) / (
                (sum(a * a for a in query_vector) ** 0.5) * (sum(b * b for b in vec) ** 0.5) + 0.0001
            )
            results.append({"id": vid, "score": similarity})
        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:top_k]

    async def batch_insert(
        self,
        vectors: List[Dict[str, Any]]
    ) -> int:
        await asyncio.sleep(0.02)
        for v in vectors:
            self._vectors[v["id"]] = v["vector"]
        return len(vectors)


class LLMCallSimulator:
    def __init__(self, avg_latency_ms: float = 50.0):
        self.avg_latency_ms = avg_latency_ms

    async def generate(self, prompt: str, max_tokens: int = 100) -> str:
        await asyncio.sleep(self.avg_latency_ms / 1000.0)
        return f"Generated response for: {prompt[:50]}..."


async def run_memory_write_benchmark(
    benchmarker: PerformanceBenchmarker,
    iterations: int = 100
) -> BenchmarkResult:
    store = MemoryStoreSimulator()

    async def write_operation():
        mem = MockMemoryObject(f"Test memory content {time.time()}")
        await store.write_memory(mem)

    result = await benchmarker.run_benchmark(
        test_name="memory_write",
        test_func=write_operation,
        iterations=iterations,
        warmup_iterations=10,
        metadata={"store_size": store.count()}
    )
    return result


async def run_memory_recall_benchmark(
    benchmarker: PerformanceBenchmarker,
    iterations: int = 100
) -> BenchmarkResult:
    store = MemoryStoreSimulator()
    for i in range(50):
        await store.write_memory(MockMemoryObject(f"Memory {i} content"))

    async def recall_operation():
        await store.search_memories("test query", top_k=10)

    result = await benchmarker.run_benchmark(
        test_name="memory_recall",
        test_func=recall_operation,
        iterations=iterations,
        warmup_iterations=10,
        metadata={"index_size": store.count()}
    )
    return result


async def run_vector_search_benchmark(
    benchmarker: PerformanceBenchmarker,
    iterations: int = 100
) -> BenchmarkResult:
    vector_store = VectorSearchSimulator()
    for i in range(100):
        vec = [hash(f"vec_{i}_{j}") % 100 / 100.0 for j in range(128)]
        await vector_store.insert_vector(f"vec_{i}", vec, {"index": i})

    async def search_operation():
        query_vec = [hash(f"query_{j}") % 100 / 100.0 for j in range(128)]
        await vector_store.search(query_vec, top_k=10)

    result = await benchmarker.run_benchmark(
        test_name="vector_search",
        test_func=search_operation,
        iterations=iterations,
        warmup_iterations=10,
        metadata={"vector_count": len(vector_store._vectors)}
    )
    return result


async def run_end_to_end_benchmark(
    benchmarker: PerformanceBenchmarker,
    iterations: int = 50
) -> BenchmarkResult:
    store = MemoryStoreSimulator()
    vector_store = VectorSearchSimulator()
    llm = LLMCallSimulator(avg_latency_ms=30.0)

    async def e2e_operation():
        content = f"E2E test content {time.time()}"
        mem = MockMemoryObject(content)
        await store.write_memory(mem)

        query_vec = [hash(f"query_{j}") % 100 / 100.0 for j in range(128)]
        await vector_store.search(query_vec, top_k=5)

        await llm.generate("Test prompt", max_tokens=50)

    result = await benchmarker.run_benchmark(
        test_name="end_to_end",
        test_func=e2e_operation,
        iterations=iterations,
        warmup_iterations=5,
        metadata={"simulated": True}
    )
    return result


async def run_batch_operation_benchmark(
    benchmarker: PerformanceBenchmarker,
    iterations: int = 50
) -> BenchmarkResult:
    store = MemoryStoreSimulator()

    async def batch_operation():
        memories = [MockMemoryObject(f"Batch memory {i}") for i in range(20)]
        await store.batch_write(memories)

    result = await benchmarker.run_benchmark(
        test_name="batch_write",
        test_func=batch_operation,
        iterations=iterations,
        warmup_iterations=5,
        metadata={"batch_size": 20}
    )
    return result


async def run_all_benchmarks(
    max_accuracy_loss: float = 5.0,
    min_speed_increase: float = 30.0,
    output_dir: str = "reports"
) -> Dict[str, Any]:
    logger.info("=" * 60)
    logger.info("开始性能基准测试")
    logger.info(f"目标: 速度提升 ≥ {min_speed_increase}%, 精度损失 ≤ {max_accuracy_loss}%")
    logger.info("=" * 60)

    benchmarker = create_benchmark_runner(
        max_accuracy_loss=max_accuracy_loss,
        min_speed_increase=min_speed_increase
    )

    monitor = start_monitoring(sample_interval=0.5, max_samples=500)

    try:
        results: List[BenchmarkResult] = []

        logger.info("\n[1/5] 执行内存写入基准测试...")
        memory_write_result = await run_memory_write_benchmark(benchmarker, iterations=100)
        results.append(memory_write_result)

        logger.info("\n[2/5] 执行记忆检索基准测试...")
        memory_recall_result = await run_memory_recall_benchmark(benchmarker, iterations=100)
        results.append(memory_recall_result)

        logger.info("\n[3/5] 执行向量搜索基准测试...")
        vector_search_result = await run_vector_search_benchmark(benchmarker, iterations=100)
        results.append(vector_search_result)

        logger.info("\n[4/5] 执行批量操作基准测试...")
        batch_result = await run_batch_operation_benchmark(benchmarker, iterations=50)
        results.append(batch_result)

        logger.info("\n[5/5] 执行端到端基准测试...")
        e2e_result = await run_end_to_end_benchmark(benchmarker, iterations=50)
        results.append(e2e_result)

        monitor_summary = monitor.get_summary()

        logger.info("\n" + "=" * 60)
        logger.info("性能基准测试完成")
        logger.info("=" * 60)

        baseline_results = []
        optimized_results = []

        for r in results:
            baseline_file = benchmarker.save_result(r, f"baseline_{r.test_name}.json")
            baseline_results.append(baseline_file)

        report = benchmarker.generate_report(results, report_format="markdown")
        report_file = Path(output_dir) / f"performance_benchmark_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
        report_file.write_text(report, encoding="utf-8")
        logger.info(f"\n性能报告已生成: {report_file}")

        summary_data = {
            "timestamp": datetime.now().isoformat(),
            "configuration": {
                "max_accuracy_loss": max_accuracy_loss,
                "min_speed_increase": min_speed_increase,
            },
            "benchmark_results": [
                {
                    "test_name": r.test_name,
                    "duration_seconds": r.duration_seconds,
                    "throughput": r.optimized.throughput if r.optimized else 0,
                    "avg_latency_ms": r.optimized.avg_latency_ms if r.optimized else 0,
                    "p95_latency_ms": r.optimized.p95_latency_ms if r.optimized else 0,
                    "cpu_usage_percent": r.optimized.cpu_usage_percent if r.optimized else 0,
                    "memory_usage_mb": r.optimized.memory_usage_mb if r.optimized else 0,
                }
                for r in results
            ],
            "monitor_summary": monitor_summary,
            "reports": {
                "markdown": str(report_file),
                "baseline_files": baseline_results,
            }
        }

        summary_file = Path(output_dir) / f"performance_summary_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        summary_file.write_text(json.dumps(summary_data, indent=2, ensure_ascii=False), encoding="utf-8")
        logger.info(f"性能摘要已保存: {summary_file}")

        print("\n" + report)

        return summary_data

    finally:
        stop_monitoring()


def main():
    import argparse

    parser = argparse.ArgumentParser(description="运行性能基准测试")
    parser.add_argument(
        "--max-accuracy-loss",
        type=float,
        default=5.0,
        help="最大精度损失百分比 (默认: 5.0)"
    )
    parser.add_argument(
        "--min-speed-increase",
        type=float,
        default=30.0,
        help="最小速度提升百分比 (默认: 30.0)"
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default="reports",
        help="输出目录 (默认: reports)"
    )

    args = parser.parse_args()

    asyncio.run(run_all_benchmarks(
        max_accuracy_loss=args.max_accuracy_loss,
        min_speed_increase=args.min_speed_increase,
        output_dir=args.output_dir
    ))


if __name__ == "__main__":
    main()
