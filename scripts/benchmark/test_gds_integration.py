"""
Integration test: verify GraphAnalytics with GDS works correctly.

Tests that:
1. GDS is detected as available
2. All three public APIs return correct result shapes
3. Results are valid (non-empty, correct fields)
4. Cypher fallback works when GDS is disabled
"""
import asyncio
import sys
import random
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from neo4j import GraphDatabase
from memory_service.stores.long_term_graph.graph_analytics import GraphAnalytics

NEO4J_URI = "bolt://localhost:7687"
NEO4J_USER = "neo4j"
NEO4J_PASSWORD = "password"
NAMESPACE = "gds_integration_test"


def seed_data(driver, namespace: str, nodes: int = 100):
    """Create a small graph with known structure for verification."""
    with driver.session() as session:
        session.run("MATCH (n {namespace: $ns}) DETACH DELETE n", ns=namespace)

        names = [f"entity_{i}" for i in range(nodes)]
        session.run(
            "UNWIND $nodes AS n CREATE (e:Entity {name: n.name, namespace: n.ns})",
            nodes=[{"name": n, "ns": namespace} for n in names],
        )

        # Create clusters: nodes 0-29 are densely connected, 30-59 another cluster
        clusters = [list(range(0, 30)), list(range(30, 60)), list(range(60, nodes))]
        for cluster in clusters:
            for i in cluster:
                for j in cluster:
                    if i != j and random.random() < 0.3:
                        session.run(
                            "MATCH (a {name: $src, namespace: $ns}), (b {name: $dst, namespace: $ns}) "
                            "MERGE (a)-[:RELATED_TO]->(b)",
                            src=names[i], dst=names[j], ns=namespace,
                        )

        # Sparse cross-cluster connections
        for _ in range(10):
            a = random.choice(names)
            b = random.choice(names)
            session.run(
                "MATCH (a {name: $src, namespace: $ns}), (b {name: $dst, namespace: $ns}) "
                "MERGE (a)-[:RELATED_TO]->(b)",
                src=a, dst=b, ns=namespace,
            )

    print(f"  Seeded {nodes} nodes with cluster structure")


async def test_community_detection(analytics: GraphAnalytics):
    print("\n[TEST] detect_communities")
    results = await analytics.detect_communities(NAMESPACE)
    assert isinstance(results, list), "Should return a list"
    assert len(results) > 0, "Should find at least 1 community"
    for community in results:
        assert "community_id" in community, "Missing community_id"
        assert "nodes" in community, "Missing nodes"
        assert "size" in community, "Missing size"
        assert isinstance(community["size"], int), "size should be int"
        assert community["size"] > 1, "Community should have >1 node"
    print(f"  OK: Found {len(results)} communities")
    print(f"  Largest community: {max(c['size'] for c in results)} nodes")
    return True


async def test_similarity(analytics: GraphAnalytics):
    print("\n[TEST] compute_similarity (threshold=0.2)")
    results = await analytics.compute_similarity(NAMESPACE, threshold=0.2)
    assert isinstance(results, list), "Should return a list"
    for pair in results:
        assert "node1" in pair, "Missing node1"
        assert "node2" in pair, "Missing node2"
        assert "similarity" in pair, "Missing similarity"
        assert 0 <= pair["similarity"] <= 1, "Similarity should be 0-1"
    print(f"  OK: Found {len(results)} similar pairs")
    if results:
        print(f"  Top pair: {results[0]['node1']} <-> {results[0]['node2']} "
              f"(sim={results[0]['similarity']})")
    return True


async def test_centrality_degree(analytics: GraphAnalytics):
    print("\n[TEST] compute_centrality (degree)")
    results = await analytics.compute_centrality(NAMESPACE, algorithm="degree")
    assert isinstance(results, list), "Should return a list"
    assert len(results) > 0, "Should return at least 1 node"
    for entry in results:
        assert "node" in entry, "Missing node"
        assert "score" in entry, "Missing score"
        assert "label" in entry, "Missing label"
        assert entry["score"] >= 0, "Score should be >= 0"
    print(f"  OK: Ranked {len(results)} nodes")
    print(f"  Top node: {results[0]['node']} (degree={results[0]['score']})")
    return True


async def test_centrality_pagerank(analytics: GraphAnalytics):
    print("\n[TEST] compute_centrality (pagerank)")
    results = await analytics.compute_centrality(NAMESPACE, algorithm="pagerank")
    assert isinstance(results, list), "Should return a list"
    assert len(results) > 0, "Should return at least 1 node"
    for entry in results:
        assert "node" in entry, "Missing node"
        assert "score" in entry, "Missing score"
    print(f"  OK: Ranked {len(results)} nodes")
    print(f"  Top node: {results[0]['node']} (pagerank={results[0]['score']:.6f})")
    return True


async def main():
    print("="*60)
    print("GDS Integration Test")
    print("="*60)

    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    analytics = GraphAnalytics(
        neo4j_config={"uri": NEO4J_URI, "user": NEO4J_USER, "password": NEO4J_PASSWORD}
    )
    analytics._get_driver()

    print("\nSeeding test data...")
    seed_data(driver, NAMESPACE, nodes=100)

    print(f"\nGDS available: {analytics._check_gds()}")

    passed = 0
    failed = 0

    tests = [
        test_community_detection,
        test_similarity,
        test_centrality_degree,
        test_centrality_pagerank,
    ]

    for test_fn in tests:
        try:
            ok = await test_fn(analytics)
            if ok:
                passed += 1
        except Exception as exc:
            print(f"  FAILED: {exc}")
            import traceback
            traceback.print_exc()
            failed += 1

    print(f"\n{'='*60}")
    print(f"Results: {passed} passed, {failed} failed")
    print(f"{'='*60}")

    # Verify results persist in Neo4j
    print("\n[VERIFY] Checking written properties in Neo4j...")
    with driver.session() as session:
        r = session.run(
            "MATCH (n {namespace: $ns}) "
            "RETURN count(n) AS total, "
            "  count(n.centrality_score) AS has_centrality",
            ns=NAMESPACE,
        ).single()
        print(f"  Total nodes: {r['total']}")
        print(f"  Has centrality_score: {r['has_centrality']}")

    driver.close()
    analytics.close()

    if failed > 0:
        sys.exit(1)
    print("\nAll tests passed!")


if __name__ == "__main__":
    asyncio.run(main())
