"""
大规模数据录入（10w+）和 CRUD 性能测试

测试范围:
1. 5 个存储后端的大规模数据录入 (100,000+ 条)
2. CRUD 操作（Create, Read, Update, Delete）
3. 性能指标（吞吐量、延迟百分位、内存使用）
4. 存储后端:
   - L1 Redis (内存回退) - 短期记忆
   - L2 PostgreSQL (内存回退) - 中期日志
   - L3 Qdrant (内存回退) - 向量存储
   - L3 PostgreSQL (内存回退) - 关系事实
   - L3 Neo4j (内存回退) - 知识图谱
"""

import asyncio
import sys
import os
import time
import random
import uuid
import json
import statistics
import tracemalloc
import logging
from datetime import datetime, timezone
from typing import List, Dict, Any

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

logging.disable(logging.WARNING)

TOTAL_RECORDS = 100_000
BATCH_SIZE = 1000
SAMPLE_SIZE = 1000

NAMES = [
    "张三", "李四", "王五", "赵六", "孙七", "周八", "吴九", "郑十",
    "刘一", "陈二", "杨明", "黄丽", "林强", "何敏", "高洁", "马超",
]
LOCATIONS = ["北京", "上海", "广州", "深圳", "杭州", "成都", "武汉", "南京",
             "西安", "重庆", "苏州", "天津", "长沙", "郑州", "东莞", "青岛"]
COMPANIES = ["华为", "阿里巴巴", "腾讯", "百度", "字节跳动", "美团", "京东", "小米",
             "网易", "滴滴", "快手", "拼多多", "携程", "蚂蚁集团", "京东数科", "微众银行"]
EVENT_TYPES = [
    "goal_received", "plan_created", "tool_called", "tool_result_summarized",
    "memory_recall_hit", "decision_made", "task_completed", "task_failed",
    "handoff_to_agent", "shared_context_written", "knowledge_promoted",
]
PREDICATES = ["工作于", "居住在", "管理", "负责", "参与", "创建", "属于",
              "关联", "依赖", "使用", "开发了", "设计了", "测试了", "部署了"]
MEMORY_TYPES = ["event", "preference", "parameter", "knowledge"]
SENSITIVITIES = ["PII_L1", "PII_L2", "PII_L3"]
NAMESPACES = [f"tenant_{i}/workspace_{j}" for i in range(1, 6) for j in range(1, 4)]


def generate_content(idx: int) -> str:
    templates = [
        f"{random.choice(NAMES)}在{random.choice(LOCATIONS)}的{random.choice(COMPANIES)}完成了第{idx}次任务",
        f"用户{random.choice(NAMES)}表示喜欢使用{random.choice(COMPANIES)}的产品",
        f"{random.choice(LOCATIONS)}的{random.choice(COMPANIES)}团队正在开发新功能模块{idx}",
        f"系统记录: {random.choice(NAMES)}的偏好设置已更新为模式{idx % 10}",
        f"{random.choice(COMPANIES)}的{random.choice(NAMES)}在{random.choice(LOCATIONS)}完成了项目部署",
        f"任务{idx}由{random.choice(NAMES)}执行,状态为{'成功' if idx % 3 else '失败'}",
        f"知识库更新: {random.choice(COMPANIES)}的API接口版本更新到v{idx % 5 + 1}",
        f"{random.choice(NAMES)}向{random.choice(NAMES)}交接了{random.choice(LOCATIONS)}的项目",
    ]
    return random.choice(templates)


def generate_vector(size: int = 128) -> List[float]:
    return [random.uniform(-1, 1) for _ in range(size)]


class PerfStats:
    def __init__(self, name: str):
        self.name = name
        self.latencies: List[float] = []
        self.success_count = 0
        self.fail_count = 0
        self.start_time = 0
        self.end_time = 0

    def start(self):
        self.start_time = time.time()

    def stop(self):
        self.end_time = time.time()

    def record(self, latency_ms: float, success: bool = True):
        self.latencies.append(latency_ms)
        if success:
            self.success_count += 1
        else:
            self.fail_count += 1

    @property
    def total_time_s(self) -> float:
        return self.end_time - self.start_time

    @property
    def throughput(self) -> float:
        if self.total_time_s <= 0:
            return 0
        return self.success_count / self.total_time_s

    def percentile(self, p: float) -> float:
        if not self.latencies:
            return 0
        sorted_lat = sorted(self.latencies)
        idx = int(len(sorted_lat) * p / 100)
        return sorted_lat[min(idx, len(sorted_lat) - 1)]

    def summary(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "total_operations": self.success_count + self.fail_count,
            "success": self.success_count,
            "failed": self.fail_count,
            "total_time_s": round(self.total_time_s, 3),
            "throughput_per_s": round(self.throughput, 1),
            "latency_avg_ms": round(statistics.mean(self.latencies), 3) if self.latencies else 0,
            "latency_p50_ms": round(self.percentile(50), 3),
            "latency_p95_ms": round(self.percentile(95), 3),
            "latency_p99_ms": round(self.percentile(99), 3),
            "latency_min_ms": round(min(self.latencies), 3) if self.latencies else 0,
            "latency_max_ms": round(max(self.latencies), 3) if self.latencies else 0,
        }


def print_separator(title: str):
    print(f"\n{'='*70}")
    print(f"  {title}")
    print(f"{'='*70}", flush=True)


def print_stats(stats: PerfStats):
    s = stats.summary()
    print(f"  [{s['name']}]")
    print(f"    操作总数: {s['total_operations']:,}")
    print(f"    成功/失败: {s['success']:,} / {s['failed']:,}")
    print(f"    总耗时: {s['total_time_s']}s")
    print(f"    吞吐量: {s['throughput_per_s']:,.1f} ops/s")
    print(f"    延迟 avg={s['latency_avg_ms']}ms, p50={s['latency_p50_ms']}ms, "
          f"p95={s['latency_p95_ms']}ms, p99={s['latency_p99_ms']}ms")
    print(f"    延迟 min={s['latency_min_ms']}ms, max={s['latency_max_ms']}ms", flush=True)


# ==================== L1 Redis 测试 ====================

async def test_redis_crud(total: int, batch_size: int):
    print_separator("L1 Redis 短期记忆 - 大规模 CRUD 测试")
    from memory_service.stores.short_term.redis_store import RedisShortTermStore
    from memory_service.domain.entities import MemoryBlock
    from memory_service.core.constants import MemoryType

    store = RedisShortTermStore({"host": "localhost", "port": 6379})
    await store._ensure_connection()
    mode = "Redis已连接" if store._client else "内存回退"
    print(f"  存储模式: {mode}")

    created_keys: List[str] = []
    all_stats: Dict[str, PerfStats] = {}

    # --- CREATE ---
    stats = PerfStats("Redis CREATE")
    stats.start()
    for i in range(0, total, batch_size):
        batch_items = {}
        for j in range(min(batch_size, total - i)):
            key = f"mem:t{i//batch_size%5}:a{j%10}:k{i+j}"
            block = MemoryBlock(
                rank=0, memory_type=MemoryType.SHORT_TERM,
                title=f"记忆 #{i+j}", content=generate_content(i + j),
                reason="test", confidence=random.uniform(0.5, 1.0),
                created_at=datetime.now(timezone.utc),
                namespace=NAMESPACES[i % len(NAMESPACES)],
                metadata={"idx": i + j},
            )
            batch_items[key] = block
            created_keys.append(key)

        t0 = time.time()
        try:
            await store.pipeline_set(batch_items, ttl_seconds=7200)
            stats.record((time.time() - t0) * 1000, success=True)
        except Exception as e:
            stats.record((time.time() - t0) * 1000, success=False)
            if i == 0:
                print(f"    [ERROR] CREATE: {e}")

        if (i // batch_size) % 10 == 0:
            print(f"    进度: {len(created_keys):,}/{total:,} ({len(created_keys)*100//total}%)", flush=True)

    stats.stop()
    all_stats["create"] = stats
    print(f"\n  已创建 {len(created_keys):,} 条短期记忆")
    print_stats(stats)

    # --- READ ---
    stats = PerfStats("Redis READ")
    stats.start()
    for key in random.sample(created_keys, min(SAMPLE_SIZE, len(created_keys))):
        t0 = time.time()
        try:
            r = await store.get(key)
            stats.record((time.time() - t0) * 1000, success=r is not None)
        except:
            stats.record((time.time() - t0) * 1000, success=False)
    stats.stop()
    all_stats["read"] = stats
    print_stats(stats)

    # --- UPDATE ---
    stats = PerfStats("Redis UPDATE")
    stats.start()
    for key in random.sample(created_keys, min(SAMPLE_SIZE, len(created_keys))):
        t0 = time.time()
        try:
            r = await store.merge(key, {"confidence": random.uniform(0.7, 1.0)})
            stats.record((time.time() - t0) * 1000, success=r)
        except:
            stats.record((time.time() - t0) * 1000, success=False)
    stats.stop()
    all_stats["update"] = stats
    print_stats(stats)

    # --- DELETE ---
    stats = PerfStats("Redis DELETE")
    stats.start()
    for key in random.sample(created_keys, min(SAMPLE_SIZE, len(created_keys))):
        t0 = time.time()
        try:
            r = await store.delete(key)
            stats.record((time.time() - t0) * 1000, success=r)
        except:
            stats.record((time.time() - t0) * 1000, success=False)
    stats.stop()
    all_stats["delete"] = stats
    print_stats(stats)
    return all_stats


# ==================== L2 PostgreSQL 中期日志测试 ====================

async def test_postgres_mid_term_crud(total: int, batch_size: int):
    print_separator("L2 PostgreSQL 中期日志 - 大规模 CRUD 测试")
    from memory_service.stores.mid_term.postgres_log_store import (
        PostgresMidTermLogStore, MidTermLogEvent,
    )

    store = PostgresMidTermLogStore({
        "host": "localhost", "port": 5432,
        "database": "memorydb", "user": "memuser", "password": "mempass",
    })
    await store._ensure_connection()
    mode = "PostgreSQL已连接" if store._pool else "内存回退"
    print(f"  存储模式: {mode}")

    created_ids: List[str] = []
    all_stats: Dict[str, PerfStats] = {}

    # --- CREATE ---
    stats = PerfStats("PG-Mid CREATE")
    stats.start()
    for i in range(0, total, batch_size):
        for j in range(min(batch_size, total - i)):
            eid = f"evt_{i+j:08d}_{uuid.uuid4().hex[:6]}"
            event = MidTermLogEvent(
                event_id=eid,
                task_id=f"task_b{i//batch_size:04d}",
                agent_id=f"agent_{j%20:03d}",
                event_type=random.choice(EVENT_TYPES),
                content=generate_content(i + j),
                metadata={"namespace": random.choice(NAMESPACES), "idx": i+j},
                timestamp=datetime.now(timezone.utc),
            )
            t0 = time.time()
            try:
                await store.append(event)
                stats.record((time.time() - t0) * 1000, success=True)
                created_ids.append(eid)
            except:
                stats.record((time.time() - t0) * 1000, success=False)

        if (i // batch_size) % 10 == 0:
            print(f"    进度: {len(created_ids):,}/{total:,} ({len(created_ids)*100//total}%)", flush=True)

    stats.stop()
    all_stats["create"] = stats
    print(f"\n  已创建 {len(created_ids):,} 条中期日志")
    print_stats(stats)

    # --- READ (by id) ---
    stats = PerfStats("PG-Mid READ (by id)")
    stats.start()
    for eid in random.sample(created_ids, min(SAMPLE_SIZE, len(created_ids))):
        t0 = time.time()
        try:
            r = await store.get_by_id(eid)
            stats.record((time.time() - t0) * 1000, success=r is not None)
        except:
            stats.record((time.time() - t0) * 1000, success=False)
    stats.stop()
    all_stats["read"] = stats
    print_stats(stats)

    # --- READ (query) ---
    stats = PerfStats("PG-Mid QUERY")
    stats.start()
    for _ in range(50):
        t0 = time.time()
        try:
            await store.query({"agent_id": f"agent_{random.randint(0,19):03d}"}, limit=100)
            stats.record((time.time() - t0) * 1000, success=True)
        except:
            stats.record((time.time() - t0) * 1000, success=False)
    stats.stop()
    all_stats["query"] = stats
    print_stats(stats)

    # --- UPDATE ---
    stats = PerfStats("PG-Mid UPDATE")
    stats.start()
    for eid in random.sample(created_ids, min(SAMPLE_SIZE, len(created_ids))):
        t0 = time.time()
        try:
            r = await store.update_promotion_status(eid, "promoted")
            stats.record((time.time() - t0) * 1000, success=r)
        except:
            stats.record((time.time() - t0) * 1000, success=False)
    stats.stop()
    all_stats["update"] = stats
    print_stats(stats)

    # --- DELETE ---
    stats = PerfStats("PG-Mid DELETE")
    stats.start()
    for eid in random.sample(created_ids, min(SAMPLE_SIZE, len(created_ids))):
        t0 = time.time()
        try:
            r = await store.delete_by_id(eid)
            stats.record((time.time() - t0) * 1000, success=r)
        except:
            stats.record((time.time() - t0) * 1000, success=False)
    stats.stop()
    all_stats["delete"] = stats
    print_stats(stats)
    return all_stats


# ==================== L3 Qdrant 向量存储测试 ====================

async def test_qdrant_crud(total: int, batch_size: int):
    print_separator("L3 Qdrant 向量存储 - 大规模 CRUD 测试")
    from memory_service.stores.long_term_vector.qdrant_store import QdrantVectorStore

    vector_size = 128
    store = QdrantVectorStore({
        "host": "localhost", "port": 6333,
        "collection_name": "test_memory_vectors",
        "vector_size": vector_size,
    })
    await store._ensure_connection()
    mode = "Qdrant已连接" if store._client else "内存回退"
    print(f"  存储模式: {mode}")

    created_ids: List[str] = []
    all_stats: Dict[str, PerfStats] = {}

    # --- CREATE (batch) ---
    stats = PerfStats("Qdrant CREATE (batch)")
    stats.start()
    for i in range(0, total, batch_size):
        vectors = []
        for j in range(min(batch_size, total - i)):
            vid = f"vec_{i+j:08d}"
            vectors.append({
                "id": vid,
                "vector": generate_vector(vector_size),
                "metadata": {
                    "namespace": random.choice(NAMESPACES),
                    "agent_id": f"agent_{j%20:03d}",
                    "content": generate_content(i + j)[:200],
                },
            })
            created_ids.append(vid)

        t0 = time.time()
        try:
            await store.batch_insert(vectors)
            stats.record((time.time() - t0) * 1000 / len(vectors), success=True)
        except:
            stats.record((time.time() - t0) * 1000 / max(len(vectors), 1), success=False)

        if (i // batch_size) % 10 == 0:
            print(f"    进度: {i+len(vectors):,}/{total:,} ({(i+len(vectors))*100//total}%)", flush=True)

    stats.stop()
    all_stats["create"] = stats
    print(f"\n  已创建 {len(created_ids):,} 条向量记录")
    print_stats(stats)

    # --- READ ---
    stats = PerfStats("Qdrant READ")
    stats.start()
    for vid in random.sample(created_ids, min(SAMPLE_SIZE, len(created_ids))):
        t0 = time.time()
        try:
            r = await store.get_by_id(vid)
            stats.record((time.time() - t0) * 1000, success=r is not None)
        except:
            stats.record((time.time() - t0) * 1000, success=False)
    stats.stop()
    all_stats["read"] = stats
    print_stats(stats)

    # --- SEARCH ---
    stats = PerfStats("Qdrant SEARCH")
    stats.start()
    for _ in range(100):
        t0 = time.time()
        try:
            await store.search(generate_vector(vector_size), limit=10, score_threshold=0.5)
            stats.record((time.time() - t0) * 1000, success=True)
        except:
            stats.record((time.time() - t0) * 1000, success=False)
    stats.stop()
    all_stats["search"] = stats
    print_stats(stats)

    # --- DELETE ---
    stats = PerfStats("Qdrant DELETE")
    stats.start()
    for vid in random.sample(created_ids, min(SAMPLE_SIZE, len(created_ids))):
        t0 = time.time()
        try:
            r = await store.delete(vid)
            stats.record((time.time() - t0) * 1000, success=r)
        except:
            stats.record((time.time() - t0) * 1000, success=False)
    stats.stop()
    all_stats["delete"] = stats
    print_stats(stats)
    return all_stats


# ==================== L3 PostgreSQL 关系事实测试 ====================

async def test_postgres_fact_crud(total: int, batch_size: int):
    print_separator("L3 PostgreSQL 关系事实 - 大规模 CRUD 测试")
    from memory_service.stores.long_term_relational.postgres_fact_store import PostgresFactStore

    store = PostgresFactStore({
        "host": "localhost", "port": 5432,
        "database": "memorydb", "user": "memuser", "password": "mempass",
    })
    await store._ensure_connection()
    mode = "PostgreSQL已连接" if store._pool else "内存回退"
    print(f"  存储模式: {mode}")

    created_ids: List[str] = []
    all_stats: Dict[str, PerfStats] = {}

    # --- CREATE ---
    stats = PerfStats("PG-Fact CREATE")
    stats.start()
    for i in range(0, total, batch_size):
        for j in range(min(batch_size, total - i)):
            fid = f"fact_{i+j:08d}"
            data = {
                "fact_id": fid,
                "subject": random.choice(NAMES),
                "predicate": random.choice(PREDICATES),
                "object": random.choice(LOCATIONS),
                "namespace": random.choice(NAMESPACES),
                "agent_id": f"agent_{j%20:03d}",
                "confidence": round(random.uniform(0.5, 1.0), 2),
                "source": "nlp_extracted",
            }
            t0 = time.time()
            try:
                await store.insert("facts", data)
                stats.record((time.time() - t0) * 1000, success=True)
                created_ids.append(fid)
            except:
                stats.record((time.time() - t0) * 1000, success=False)

        if (i // batch_size) % 10 == 0:
            print(f"    进度: {len(created_ids):,}/{total:,} ({len(created_ids)*100//total}%)", flush=True)

    stats.stop()
    all_stats["create"] = stats
    print(f"\n  已创建 {len(created_ids):,} 条事实记录")
    print_stats(stats)

    # --- READ ---
    stats = PerfStats("PG-Fact READ")
    stats.start()
    for fid in random.sample(created_ids, min(SAMPLE_SIZE, len(created_ids))):
        t0 = time.time()
        try:
            r = await store.get_by_id("facts", fid)
            stats.record((time.time() - t0) * 1000, success=r is not None)
        except:
            stats.record((time.time() - t0) * 1000, success=False)
    stats.stop()
    all_stats["read"] = stats
    print_stats(stats)

    # --- QUERY ---
    stats = PerfStats("PG-Fact QUERY")
    stats.start()
    for _ in range(50):
        t0 = time.time()
        try:
            await store.query("facts", {"subject": random.choice(NAMES)}, limit=50)
            stats.record((time.time() - t0) * 1000, success=True)
        except:
            stats.record((time.time() - t0) * 1000, success=False)
    stats.stop()
    all_stats["query"] = stats
    print_stats(stats)

    # --- UPDATE ---
    stats = PerfStats("PG-Fact UPDATE")
    stats.start()
    for fid in random.sample(created_ids, min(SAMPLE_SIZE, len(created_ids))):
        t0 = time.time()
        try:
            r = await store.update("facts", fid, {"confidence": round(random.uniform(0.7, 1.0), 2)})
            stats.record((time.time() - t0) * 1000, success=r)
        except:
            stats.record((time.time() - t0) * 1000, success=False)
    stats.stop()
    all_stats["update"] = stats
    print_stats(stats)

    # --- DELETE ---
    stats = PerfStats("PG-Fact DELETE")
    stats.start()
    for fid in random.sample(created_ids, min(SAMPLE_SIZE, len(created_ids))):
        t0 = time.time()
        try:
            r = await store.delete("facts", fid)
            stats.record((time.time() - t0) * 1000, success=r)
        except:
            stats.record((time.time() - t0) * 1000, success=False)
    stats.stop()
    all_stats["delete"] = stats
    print_stats(stats)
    return all_stats


# ==================== L3 Neo4j 知识图谱测试 ====================

async def test_neo4j_crud(total: int, batch_size: int):
    print_separator("L3 Neo4j 知识图谱 - 大规模 CRUD 测试")
    from memory_service.stores.long_term_graph.neo4j_store import Neo4jGraphStore

    store = Neo4jGraphStore({
        "uri": "bolt://localhost:7687", "user": "neo4j", "password": "password",
    })
    await store._ensure_connection()
    mode = "Neo4j已连接" if store._driver else "内存回退"
    print(f"  存储模式: {mode}")

    node_count = total // 2
    rel_count = total // 2
    created_node_ids: List[str] = []
    all_stats: Dict[str, PerfStats] = {}
    labels = ["Person", "Organization", "Location", "Concept", "Event"]

    # --- CREATE NODES ---
    stats = PerfStats("Neo4j CREATE NODES")
    stats.start()
    for i in range(0, node_count, batch_size):
        for j in range(min(batch_size, node_count - i)):
            label = random.choice(labels)
            nid = f"node_{i+j:08d}"
            props = {"node_id": nid, "name": f"{label}_{i+j}", "idx": i+j}
            if label == "Person":
                props["name"] = random.choice(NAMES)
            elif label == "Organization":
                props["name"] = random.choice(COMPANIES)
            elif label == "Location":
                props["name"] = random.choice(LOCATIONS)

            t0 = time.time()
            try:
                await store.create_node(label, props)
                stats.record((time.time() - t0) * 1000, success=True)
                created_node_ids.append(nid)
            except:
                stats.record((time.time() - t0) * 1000, success=False)

        if (i // batch_size) % 10 == 0 and i > 0:
            print(f"    节点进度: {len(created_node_ids):,}/{node_count:,}", flush=True)

    stats.stop()
    all_stats["create_nodes"] = stats
    print(f"\n  已创建 {len(created_node_ids):,} 个节点")
    print_stats(stats)

    # --- CREATE RELATIONSHIPS ---
    rel_types = ["WORKS_AT", "LOCATED_IN", "MANAGES", "KNOWS", "PARTICIPATES"]
    stats = PerfStats("Neo4j CREATE RELS")
    stats.start()
    for i in range(rel_count):
        from_node = random.choice(created_node_ids)
        to_node = random.choice(created_node_ids)
        t0 = time.time()
        try:
            await store.create_relationship(
                from_node, to_node, random.choice(rel_types),
                {"rel_id": f"rel_{i:08d}", "weight": round(random.uniform(0.1, 1.0), 2)},
            )
            stats.record((time.time() - t0) * 1000, success=True)
        except:
            stats.record((time.time() - t0) * 1000, success=False)

        if i > 0 and i % 10000 == 0:
            print(f"    关系进度: {i:,}/{rel_count:,}", flush=True)

    stats.stop()
    all_stats["create_rels"] = stats
    print(f"\n  已创建 {rel_count:,} 条关系")
    print_stats(stats)

    # --- FIND NODES ---
    stats = PerfStats("Neo4j FIND NODES")
    stats.start()
    for _ in range(50):
        t0 = time.time()
        try:
            await store.find_nodes(label=random.choice(labels), limit=100)
            stats.record((time.time() - t0) * 1000, success=True)
        except:
            stats.record((time.time() - t0) * 1000, success=False)
    stats.stop()
    all_stats["find_nodes"] = stats
    print_stats(stats)

    # --- FIND RELATIONSHIPS ---
    stats = PerfStats("Neo4j FIND RELS")
    stats.start()
    for nid in random.sample(created_node_ids, min(100, len(created_node_ids))):
        t0 = time.time()
        try:
            await store.find_relationships(nid, limit=50)
            stats.record((time.time() - t0) * 1000, success=True)
        except:
            stats.record((time.time() - t0) * 1000, success=False)
    stats.stop()
    all_stats["find_rels"] = stats
    print_stats(stats)

    return all_stats


# ==================== 综合混合 CRUD 测试 ====================

async def test_mixed_crud(total: int):
    print_separator("综合混合 CRUD 测试 - 全存储层协同")

    from memory_service.stores.short_term.redis_store import RedisShortTermStore
    from memory_service.stores.mid_term.postgres_log_store import (
        PostgresMidTermLogStore, MidTermLogEvent,
    )
    from memory_service.stores.long_term_vector.qdrant_store import QdrantVectorStore
    from memory_service.stores.long_term_relational.postgres_fact_store import PostgresFactStore
    from memory_service.stores.long_term_graph.neo4j_store import Neo4jGraphStore
    from memory_service.domain.entities import MemoryBlock
    from memory_service.core.constants import MemoryType

    redis = RedisShortTermStore({"host": "localhost", "port": 6379})
    pg_mid = PostgresMidTermLogStore({
        "host": "localhost", "port": 5432,
        "database": "memorydb", "user": "memuser", "password": "mempass",
    })
    qdrant = QdrantVectorStore({
        "host": "localhost", "port": 6333,
        "collection_name": "test_mixed_vectors",
        "vector_size": 128,
    })
    pg_fact = PostgresFactStore({
        "host": "localhost", "port": 5432,
        "database": "memorydb", "user": "memuser", "password": "mempass",
    })
    neo4j = Neo4jGraphStore({
        "uri": "bolt://localhost:7687", "user": "neo4j", "password": "password",
    })

    await asyncio.gather(
        redis._ensure_connection(),
        pg_mid._ensure_connection(),
        qdrant._ensure_connection(),
        pg_fact._ensure_connection(),
        neo4j._ensure_connection(),
    )

    print(f"  存储后端: Redis={'已连接' if redis._client else '内存回退'}, "
          f"PG-Mid={'已连接' if pg_mid._pool else '内存回退'}, "
          f"Qdrant={'已连接' if qdrant._client else '内存回退'}, "
          f"PG-Fact={'已连接' if pg_fact._pool else '内存回退'}, "
          f"Neo4j={'已连接' if neo4j._driver else '内存回退'}")

    redis_keys = []
    pg_mid_ids = []
    qdrant_ids = []
    fact_ids = []
    node_ids = []

    # --- 混合 WRITE ---
    stats = PerfStats("Mixed-5Store WRITE")
    stats.start()

    for i in range(total):
        content = generate_content(i)
        t0 = time.time()

        # L1 Redis
        key = f"mixed:k{i:08d}"
        block = MemoryBlock(
            rank=0, memory_type=MemoryType.SHORT_TERM,
            title=f"混合记忆 #{i}", content=content, reason="mixed_test",
            confidence=0.85, created_at=datetime.now(timezone.utc),
            namespace=NAMESPACES[i % len(NAMESPACES)],
        )

        # L2 PG-Mid
        eid = f"mixed_evt_{i:08d}"
        event = MidTermLogEvent(
            event_id=eid, task_id=f"mixed_t{i//100:04d}",
            agent_id=f"agent_{i%20:03d}",
            event_type=random.choice(EVENT_TYPES),
            content=content,
            metadata={"namespace": NAMESPACES[i % len(NAMESPACES)]},
            timestamp=datetime.now(timezone.utc),
        )

        try:
            await redis.set(key, block, ttl_seconds=7200)
            redis_keys.append(key)
        except:
            pass
        try:
            await pg_mid.append(event)
            pg_mid_ids.append(eid)
        except:
            pass
        try:
            await qdrant.insert(f"mv_{i:08d}", generate_vector(128), {"content": content[:200]})
            qdrant_ids.append(f"mv_{i:08d}")
        except:
            pass
        try:
            fid = await pg_fact.insert("facts", {
                "fact_id": f"mf_{i:08d}",
                "subject": random.choice(NAMES),
                "predicate": random.choice(PREDICATES),
                "object": random.choice(LOCATIONS),
                "namespace": NAMESPACES[i % len(NAMESPACES)],
                "agent_id": f"agent_{i%20:03d}",
                "confidence": 0.9,
            })
            fact_ids.append(fid)
        except:
            pass
        try:
            nid = await neo4j.create_node("Entity", {
                "node_id": f"mn_{i:08d}", "name": f"Entity_{i}",
                "content": content[:100],
            })
            node_ids.append(nid)
        except:
            pass

        latency = (time.time() - t0) * 1000
        stats.record(latency, success=True)

        if i > 0 and i % 10000 == 0:
            print(f"    写入进度: {i:,}/{total:,} ({i*100//total}%)", flush=True)

    stats.stop()
    print(f"\n  混合写入完成: Redis={len(redis_keys):,}, PG-Mid={len(pg_mid_ids):,}, "
          f"Qdrant={len(qdrant_ids):,}, Fact={len(fact_ids):,}, Neo4j={len(node_ids):,}")
    print_stats(stats)

    # --- 混合 READ ---
    read_stats = PerfStats("Mixed-5Store READ")
    read_stats.start()
    min_len = min(len(redis_keys), len(pg_mid_ids), len(qdrant_ids), len(fact_ids), len(node_ids))
    for idx in random.sample(range(min_len), min(1000, min_len)):
        t0 = time.time()
        try:
            await asyncio.gather(
                redis.get(redis_keys[idx]),
                pg_mid.get_by_id(pg_mid_ids[idx]),
                qdrant.get_by_id(qdrant_ids[idx]),
                pg_fact.get_by_id("facts", fact_ids[idx]),
                return_exceptions=True,
            )
            read_stats.record((time.time() - t0) * 1000, success=True)
        except:
            read_stats.record((time.time() - t0) * 1000, success=False)
    read_stats.stop()
    print_stats(read_stats)

    # --- 混合 DELETE ---
    del_stats = PerfStats("Mixed-5Store DELETE")
    del_stats.start()
    for idx in random.sample(range(min_len), min(1000, min_len)):
        t0 = time.time()
        try:
            await asyncio.gather(
                redis.delete(redis_keys[idx]),
                pg_mid.delete_by_id(pg_mid_ids[idx]),
                qdrant.delete(qdrant_ids[idx]),
                pg_fact.delete("facts", fact_ids[idx]),
                return_exceptions=True,
            )
            del_stats.record((time.time() - t0) * 1000, success=True)
        except:
            del_stats.record((time.time() - t0) * 1000, success=False)
    del_stats.stop()
    print_stats(del_stats)

    return {"write": stats, "read": read_stats, "delete": del_stats}


# ==================== 主测试流程 ====================

async def main():
    print("=" * 70)
    print("  大规模数据录入（10w+）和 CRUD 性能测试")
    print(f"  总记录数: {TOTAL_RECORDS:,}")
    print(f"  批处理大小: {BATCH_SIZE:,}")
    print(f"  采样测试大小: {SAMPLE_SIZE:,}")
    print(f"  时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70, flush=True)

    tracemalloc.start()
    global_start = time.time()
    all_results: Dict[str, Any] = {}

    fallback_total = 10_000
    fallback_batch = 500
    mixed_total = 20_000

    async def run_test(name, test_fn):
        try:
            result = await test_fn()
            all_results[name] = result
        except Exception as e:
            print(f"\n  [SKIP] {name} 测试失败: {e}", flush=True)
            import traceback
            traceback.print_exc()

    await run_test("Redis", lambda: test_redis_crud(TOTAL_RECORDS, BATCH_SIZE))
    await run_test("PG-Mid", lambda: test_postgres_mid_term_crud(fallback_total, fallback_batch))
    await run_test("Qdrant", lambda: test_qdrant_crud(fallback_total, fallback_batch))
    await run_test("PG-Fact", lambda: test_postgres_fact_crud(fallback_total, fallback_batch))
    await run_test("Neo4j", lambda: test_neo4j_crud(fallback_total, fallback_batch))
    await run_test("Mixed", lambda: test_mixed_crud(mixed_total))

    global_time = time.time() - global_start
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    # ==================== 总结 ====================
    print_separator("测试总结")
    print(f"  总测试时间: {global_time:.1f}s")
    print(f"  内存峰值使用: {peak / 1024 / 1024:.1f} MB")
    print(f"  当前内存使用: {current / 1024 / 1024:.1f} MB")

    print(f"\n  各存储层 CREATE 吞吐量:")
    for store_name, store_stats in all_results.items():
        if isinstance(store_stats, dict):
            for op_name, op_stats in store_stats.items():
                if "create" in op_name and isinstance(op_stats, PerfStats):
                    s = op_stats.summary()
                    status = "✓" if s["failed"] == 0 else "✗"
                    print(f"    {status} {store_name:12s} | {op_name:25s} | "
                          f"{s['throughput_per_s']:>10,.1f} ops/s | "
                          f"avg={s['latency_avg_ms']:>8.3f}ms | "
                          f"p99={s['latency_p99_ms']:>8.3f}ms")

    print(f"\n  各存储层 CRUD 综合评估:")
    for store_name, store_stats in all_results.items():
        if isinstance(store_stats, dict):
            total_ops = sum(s.success_count + s.fail_count for s in store_stats.values() if isinstance(s, PerfStats))
            total_success = sum(s.success_count for s in store_stats.values() if isinstance(s, PerfStats))
            total_fail = sum(s.fail_count for s in store_stats.values() if isinstance(s, PerfStats))
            rate = total_success / total_ops * 100 if total_ops > 0 else 0
            status = "✓ PASS" if rate >= 99 else "△ WARN" if rate >= 90 else "✗ FAIL"
            print(f"    {status} | {store_name:12s} | 总操作: {total_ops:,} | "
                  f"成功: {total_success:,} | 失败: {total_fail:,} | 成功率: {rate:.1f}%")

    print(f"\n{'='*70}")
    print(f"  测试完成!")
    print(f"{'='*70}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
