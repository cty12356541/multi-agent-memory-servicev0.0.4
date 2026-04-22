"""
GraphAnalytics 性能对比测试: 纯 Cypher vs GDS

在相同图数据上分别用两种实现跑算法，对比真实耗时。
"""
import asyncio
import time
import random
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from neo4j import GraphDatabase
from memory_service.stores.long_term_graph.graph_analytics import GraphAnalytics

NEO4J_URI = "bolt://localhost:7687"
NEO4J_USER = "neo4j"
NEO4J_PASSWORD = "password"
NAMESPACE = "benchmark_compare"


def generate_test_data(driver, namespace: str, node_count: int, avg_relations: int = 4):
    """生成测试图数据。"""
    print(f"\n{'='*60}")
    print(f"生成测试数据: {node_count} 节点")

    names = [f"node_{i}" for i in range(node_count)]
    rel_types = ["RELATED_TO", "KNOWS", "LOCATED_IN", "PART_OF",
                 "MENTIONS", "CAUSED_BY", "ASSOCIATED_WITH"]

    with driver.session() as session:
        session.run("MATCH (n {namespace: $ns}) DETACH DELETE n", ns=namespace)

        batch_size = 500
        for i in range(0, node_count, batch_size):
            batch = names[i:i+batch_size]
            params_list = [
                {"name": n, "ns": namespace}
                for n in batch
            ]
            session.run(
                "UNWIND $nodes AS n CREATE (e:Entity {name: n.name, namespace: n.ns})",
                nodes=params_list
            )

        rel_count = 0
        for i in range(node_count):
            num_rels = max(1, random.randint(1, avg_relations * 2))
            targets = random.sample(range(node_count), min(num_rels, node_count - 1))
            for target in targets:
                if target == i:
                    continue
                rel_type = random.choice(rel_types)
                session.run(
                    "MATCH (a {name: $src, namespace: $ns}), (b {name: $dst, namespace: $ns}) "
                    "MERGE (a)-[r:" + rel_type + "]->(b)",
                    src=names[i], dst=names[target], ns=namespace
                )
                rel_count += 1

    print(f"  节点: {node_count}, 关系: {rel_count}")
    return node_count, rel_count


GDS_GRAPH = "bench_gds"


def gds_project(driver, namespace: str):
    """Project graph for namespace."""
    with driver.session() as session:
        session.run(f"CALL gds.graph.drop('{GDS_GRAPH}', false)")
        session.run(
            f"CALL gds.graph.project.cypher('{GDS_GRAPH}', "
            f"'MATCH (n:Entity {{namespace: \"{namespace}\"}}) RETURN id(n) AS id', "
            f"'MATCH (a:Entity)-[r]->(b:Entity) "
            f"WHERE a.namespace = \"{namespace}\" AND b.namespace = \"{namespace}\" "
            f"RETURN id(a) AS source, id(b) AS target')"
        )


def gds_drop(driver):
    with driver.session() as session:
        session.run(f"CALL gds.graph.drop('{GDS_GRAPH}', false)")


def run_gds_community(driver, namespace: str) -> float:
    """GDS Label Propagation. Returns elapsed seconds."""
    gds_project(driver, namespace)
    with driver.session() as session:
        start = time.perf_counter()
        session.run(
            f"CALL gds.labelPropagation.mutate('{GDS_GRAPH}', {{mutateProperty: 'cid'}})"
        )
        elapsed = time.perf_counter() - start
        return elapsed


def run_gds_similarity(driver, namespace: str, threshold: float = 0.3) -> float:
    """GDS Node Similarity (stream). Returns elapsed seconds."""
    gds_project(driver, namespace)
    with driver.session() as session:
        start = time.perf_counter()
        session.run(
            f"CALL gds.nodeSimilarity.stream('{GDS_GRAPH}', "
            f"{{similarityThreshold: {threshold}}}) "
            f"YIELD node1, node2, similarity"
        )
        elapsed = time.perf_counter() - start
        return elapsed


def run_gds_degree(driver, namespace: str) -> float:
    """GDS Degree. Returns elapsed seconds."""
    gds_project(driver, namespace)
    with driver.session() as session:
        start = time.perf_counter()
        session.run(
            f"CALL gds.degree.stream('{GDS_GRAPH}') YIELD nodeId, score"
        )
        elapsed = time.perf_counter() - start
        return elapsed


def run_gds_pagerank(driver, namespace: str) -> float:
    """GDS PageRank. Returns elapsed seconds."""
    gds_project(driver, namespace)
    with driver.session() as session:
        start = time.perf_counter()
        session.run(
            f"CALL gds.pageRank.stream('{GDS_GRAPH}') YIELD nodeId, score"
        )
        elapsed = time.perf_counter() - start
        return elapsed


# ==================== Cypher implementations ====================

async def run_cypher_community(analytics, namespace: str) -> float:
    start = time.perf_counter()
    await analytics.detect_communities(namespace)
    return time.perf_counter() - start


async def run_cypher_similarity(analytics, namespace: str) -> float:
    start = time.perf_counter()
    await analytics.compute_similarity(namespace, threshold=0.3)
    return time.perf_counter() - start


async def run_cypher_degree(analytics, namespace: str) -> float:
    start = time.perf_counter()
    await analytics.compute_centrality(namespace, algorithm="degree")
    return time.perf_counter() - start


async def run_cypher_pagerank(analytics, namespace: str) -> float:
    start = time.perf_counter()
    await analytics.compute_centrality(namespace, algorithm="pagerank")
    return time.perf_counter() - start


# ==================== Main ====================

async def main():
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    analytics = GraphAnalytics(
        neo4j_config={"uri": NEO4J_URI, "user": NEO4J_USER, "password": NEO4J_PASSWORD}
    )
    analytics._get_driver()

    test_sizes = [50, 200, 500]

    comparison = {}

    for size in test_sizes:
        analytics._driver = None
        analytics._get_driver()

        node_count, rel_count = generate_test_data(driver, NAMESPACE, size, avg_relations=4)
        key = f"{size}节点_{rel_count}关系"
        comparison[key] = {}

        print(f"\n{'─'*40}")
        print(f"  Cypher 实现")
        print(f"{'─'*40}")
        t1 = await run_cypher_community(analytics, NAMESPACE)
        print(f"  社区检测: {t1:.4f}s")
        t2 = await run_cypher_similarity(analytics, NAMESPACE)
        print(f"  Jaccard 相似度: {t2:.4f}s")
        t3 = await run_cypher_degree(analytics, NAMESPACE)
        print(f"  度中心性: {t3:.4f}s")
        t4 = await run_cypher_pagerank(analytics, NAMESPACE)
        print(f"  PageRank: {t4:.4f}s")

        comparison[key]["Cypher"] = {
            "community_detection": round(t1, 4),
            "jaccard_similarity": round(t2, 4),
            "degree_centrality": round(t3, 4),
            "pagerank": round(t4, 4),
        }

        print(f"\n{'─'*40}")
        print(f"  GDS 实现")
        print(f"{'─'*40}")
        g1 = run_gds_community(driver, NAMESPACE)
        print(f"  社区检测: {g1:.4f}s")
        gds_drop(driver)
        g2 = run_gds_similarity(driver, NAMESPACE)
        print(f"  Jaccard 相似度: {g2:.4f}s")
        gds_drop(driver)
        g3 = run_gds_degree(driver, NAMESPACE)
        print(f"  度中心性: {g3:.4f}s")
        gds_drop(driver)
        g4 = run_gds_pagerank(driver, NAMESPACE)
        print(f"  PageRank: {g4:.4f}s")
        gds_drop(driver)

        comparison[key]["GDS"] = {
            "community_detection": round(g1, 4),
            "jaccard_similarity": round(g2, 4),
            "degree_centrality": round(g3, 4),
            "pagerank": round(g4, 4),
        }

    # Print final comparison table
    print(f"\n\n{'='*80}")
    print("对比结果汇总 (单位: 秒)")
    print(f"{'='*80}")

    for algo in ["community_detection", "jaccard_similarity", "degree_centrality", "pagerank"]:
        print(f"\n{algo}:")
        print(f"  {'规模':<15} {'Cypher':<12} {'GDS':<12} {'加速比'}")
        print(f"  {'-'*50}")
        for size in test_sizes:
            label_base = f"{size}节点"
            for k in comparison:
                if k.startswith(label_base):
                    cypher_t = comparison[k]["Cypher"][algo]
                    gds_t = comparison[k]["GDS"][algo]
                    speedup = f"{cypher_t/gds_t:.1f}x" if gds_t > 0 else "N/A"
                    print(f"  {k:<15} {cypher_t:<12.4f} {gds_t:<12.4f} {speedup}")
                    break

    driver.close()
    analytics.close()
    print(f"\n{'='*80}")
    print("测试完成!")


if __name__ == "__main__":
    asyncio.run(main())
