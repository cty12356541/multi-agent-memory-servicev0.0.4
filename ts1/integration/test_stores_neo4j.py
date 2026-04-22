"""Integration tests for Neo4j graph store backend.

Uses the ts1/conftest.py ``neo4j_driver`` session-scoped fixture.
All test nodes carry a ``test_prefix`` property so they can be cleaned up.
"""

from __future__ import annotations

import uuid

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

PREFIX = "ts1_test"


def _node_id() -> str:
    return f"{PREFIX}_{uuid.uuid4().hex[:10]}"


def _cleanup(driver, prefix: str = PREFIX):
    """Remove all nodes/relationships created by this test module."""
    with driver.session() as session:
        session.run(
            "MATCH (n) WHERE n.node_id STARTS WITH $pfx DETACH DELETE n",
            pfx=prefix,
        )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestNeo4jNodeCRUD:
    """create_node → find_nodes → update → delete lifecycle."""

    def test_create_node(self, neo4j_driver):
        """Create a node with label and properties, verify it exists."""
        nid = _node_id()
        try:
            with neo4j_driver.session() as session:
                session.run(
                    "CREATE (n:Ts1TestEntity {node_id: $nid, name: $name, score: 42})",
                    nid=nid,
                    name="test-node",
                )

                result = session.run(
                    "MATCH (n:Ts1TestEntity {node_id: $nid}) RETURN n.name AS name, n.score AS score",
                    nid=nid,
                )
                record = result.single()
                assert record is not None
                assert record["name"] == "test-node"
                assert record["score"] == 42
        finally:
            _cleanup(neo4j_driver)

    def test_find_nodes_by_label(self, neo4j_driver):
        """Find all nodes with a specific label."""
        nid1 = _node_id()
        nid2 = _node_id()
        label = f"Ts1Find_{uuid.uuid4().hex[:4]}"
        try:
            with neo4j_driver.session() as session:
                session.run(
                    f"CREATE (n:{label} {{node_id: $nid}})",
                    nid=nid1,
                )
                session.run(
                    f"CREATE (n:{label} {{node_id: $nid}})",
                    nid=nid2,
                )

                result = session.run(
                    f"MATCH (n:{label}) RETURN n.node_id AS nid"
                )
                records = result.data()
                found_ids = {r["nid"] for r in records}
                assert nid1 in found_ids
                assert nid2 in found_ids
        finally:
            _cleanup(neo4j_driver)

    def test_find_nodes_with_property_filter(self, neo4j_driver):
        """Find nodes matching a property filter."""
        nid = _node_id()
        try:
            with neo4j_driver.session() as session:
                session.run(
                    "CREATE (n:Ts1FilterTest {node_id: $nid, category: $cat})",
                    nid=nid,
                    cat="alpha",
                )

                result = session.run(
                    "MATCH (n:Ts1FilterTest) WHERE n.category = $cat RETURN n.node_id AS nid",
                    cat="alpha",
                )
                records = result.data()
                assert any(r["nid"] == nid for r in records)
        finally:
            _cleanup(neo4j_driver)

    def test_find_nodes_empty_result(self, neo4j_driver):
        """Query with non-existent filter returns empty result."""
        with neo4j_driver.session() as session:
            result = session.run(
                "MATCH (n) WHERE n.node_id = $nid RETURN n",
                nid="ts1_test_nonexistent_000",
            )
            records = result.data()
            assert len(records) == 0


class TestNeo4jRelationships:
    """create_relationship → find_relationships lifecycle."""

    def test_create_relationship(self, neo4j_driver):
        """Create a relationship between two nodes and verify it."""
        nid_a = _node_id()
        nid_b = _node_id()
        try:
            with neo4j_driver.session() as session:
                session.run(
                    "CREATE (a:Ts1Rel {node_id: $nid, name: 'A'})",
                    nid=nid_a,
                )
                session.run(
                    "CREATE (b:Ts1Rel {node_id: $nid, name: 'B'})",
                    nid=nid_b,
                )
                session.run(
                    """
                    MATCH (a:Ts1Rel {node_id: $from_id})
                    MATCH (b:Ts1Rel {node_id: $to_id})
                    CREATE (a)-[:RELATES_TO {weight: 0.9}]->(b)
                    """,
                    from_id=nid_a,
                    to_id=nid_b,
                )

                result = session.run(
                    """
                    MATCH (a:Ts1Rel {node_id: $nid})-[r:RELATES_TO]->(b)
                    RETURN type(r) AS rtype, b.node_id AS target
                    """,
                    nid=nid_a,
                )
                record = result.single()
                assert record is not None
                assert record["rtype"] == "RELATES_TO"
                assert record["target"] == nid_b
        finally:
            _cleanup(neo4j_driver)

    def test_find_relationships_outgoing(self, neo4j_driver):
        """Find outgoing relationships from a specific node."""
        nid_a = _node_id()
        nid_b = _node_id()
        nid_c = _node_id()
        try:
            with neo4j_driver.session() as session:
                session.run("CREATE (a:Ts1Out {node_id: $nid})", nid=nid_a)
                session.run("CREATE (b:Ts1Out {node_id: $nid})", nid=nid_b)
                session.run("CREATE (c:Ts1Out {node_id: $nid})", nid=nid_c)

                session.run(
                    """
                    MATCH (a:Ts1Out {node_id: $from_id}), (b:Ts1Out {node_id: $to_id})
                    CREATE (a)-[:CONNECTS]->(b)
                    """,
                    from_id=nid_a,
                    to_id=nid_b,
                )
                session.run(
                    """
                    MATCH (a:Ts1Out {node_id: $from_id}), (b:Ts1Out {node_id: $to_id})
                    CREATE (a)-[:CONNECTS]->(b)
                    """,
                    from_id=nid_a,
                    to_id=nid_c,
                )

                result = session.run(
                    """
                    MATCH (a:Ts1Out {node_id: $nid})-[r:CONNECTS]->(b)
                    RETURN b.node_id AS target
                    """,
                    nid=nid_a,
                )
                targets = {rec["target"] for rec in result.data()}
                assert targets == {nid_b, nid_c}
        finally:
            _cleanup(neo4j_driver)

    def test_find_relationships_by_type(self, neo4j_driver):
        """Filter relationships by type."""
        nid_a = _node_id()
        nid_b = _node_id()
        try:
            with neo4j_driver.session() as session:
                session.run("CREATE (a:Ts1RType {node_id: $nid})", nid=nid_a)
                session.run("CREATE (b:Ts1RType {node_id: $nid})", nid=nid_b)

                session.run(
                    """
                    MATCH (a:Ts1RType {node_id: $from_id}), (b:Ts1RType {node_id: $to_id})
                    CREATE (a)-[:KNOWS {since: 2025}]->(b)
                    """,
                    from_id=nid_a,
                    to_id=nid_b,
                )

                result = session.run(
                    """
                    MATCH (a:Ts1RType {node_id: $nid})-[r:KNOWS]->(b)
                    RETURN type(r) AS rtype
                    """,
                    nid=nid_a,
                )
                records = result.data()
                assert len(records) == 1
                assert records[0]["rtype"] == "KNOWS"
        finally:
            _cleanup(neo4j_driver)


class TestNeo4jPath:
    """find_path: shortest path between nodes."""

    def test_find_shortest_path(self, neo4j_driver):
        """Create a chain A → B → C and find path A → C."""
        nid_a = _node_id()
        nid_b = _node_id()
        nid_c = _node_id()
        try:
            with neo4j_driver.session() as session:
                session.run("CREATE (a:Ts1Path {node_id: $nid})", nid=nid_a)
                session.run("CREATE (b:Ts1Path {node_id: $nid})", nid=nid_b)
                session.run("CREATE (c:Ts1Path {node_id: $nid})", nid=nid_c)

                session.run(
                    """
                    MATCH (a:Ts1Path {node_id: $from_id}), (b:Ts1Path {node_id: $to_id})
                    CREATE (a)-[:NEXT]->(b)
                    """,
                    from_id=nid_a,
                    to_id=nid_b,
                )
                session.run(
                    """
                    MATCH (a:Ts1Path {node_id: $from_id}), (b:Ts1Path {node_id: $to_id})
                    CREATE (a)-[:NEXT]->(b)
                    """,
                    from_id=nid_b,
                    to_id=nid_c,
                )

                result = session.run(
                    """
                    MATCH path = shortestPath(
                        (from:Ts1Path {node_id: $from_id})-[*..5]-(to:Ts1Path {node_id: $to_id})
                    )
                    RETURN [node IN nodes(path) | node.node_id] AS node_ids
                    """,
                    from_id=nid_a,
                    to_id=nid_c,
                )
                record = result.single()
                assert record is not None
                assert record["node_ids"] == [nid_a, nid_b, nid_c]
        finally:
            _cleanup(neo4j_driver)

    def test_find_path_no_connection(self, neo4j_driver):
        """Two disconnected nodes return no path."""
        nid_a = _node_id()
        nid_b = _node_id()
        try:
            with neo4j_driver.session() as session:
                session.run("CREATE (a:Ts1Discon {node_id: $nid})", nid=nid_a)
                session.run("CREATE (b:Ts1Discon {node_id: $nid})", nid=nid_b)

                result = session.run(
                    """
                    MATCH path = shortestPath(
                        (from:Ts1Discon {node_id: $from_id})-[*..3]-(to:Ts1Discon {node_id: $to_id})
                    )
                    RETURN path
                    """,
                    from_id=nid_a,
                    to_id=nid_b,
                )
                record = result.single()
                assert record is None
        finally:
            _cleanup(neo4j_driver)


class TestNeo4jCypher:
    """execute_cypher: raw Cypher query execution."""

    def test_execute_cypher(self, neo4j_driver):
        """Run a raw Cypher query and inspect results."""
        nid = _node_id()
        try:
            with neo4j_driver.session() as session:
                session.run(
                    "CREATE (n:Ts1Cypher {node_id: $nid, val: 100})",
                    nid=nid,
                )

                result = session.run(
                    "MATCH (n:Ts1Cypher {node_id: $nid}) RETURN n.val AS v",
                    nid=nid,
                )
                record = result.single()
                assert record["v"] == 100
        finally:
            _cleanup(neo4j_driver)

    def test_delete_node_cascade(self, neo4j_driver):
        """DETACH DELETE removes node and its relationships."""
        nid_a = _node_id()
        nid_b = _node_id()
        try:
            with neo4j_driver.session() as session:
                session.run("CREATE (a:Ts1Del {node_id: $nid})", nid=nid_a)
                session.run("CREATE (b:Ts1Del {node_id: $nid})", nid=nid_b)
                session.run(
                    """
                    MATCH (a:Ts1Del {node_id: $from_id}), (b:Ts1Del {node_id: $to_id})
                    CREATE (a)-[:LINK]->(b)
                    """,
                    from_id=nid_a,
                    to_id=nid_b,
                )

                # Delete node A (and its relationships)
                session.run(
                    "MATCH (n:Ts1Del {node_id: $nid}) DETACH DELETE n",
                    nid=nid_a,
                )

                # Node A is gone
                result = session.run(
                    "MATCH (n:Ts1Del {node_id: $nid}) RETURN n",
                    nid=nid_a,
                )
                assert result.single() is None

                # Node B still exists
                result = session.run(
                    "MATCH (n:Ts1Del {node_id: $nid}) RETURN n",
                    nid=nid_b,
                )
                assert result.single() is not None
        finally:
            _cleanup(neo4j_driver)
