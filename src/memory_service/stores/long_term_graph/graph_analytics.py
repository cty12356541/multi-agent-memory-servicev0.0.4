"""
Graph Analytics Module

Supports community detection, node similarity, and centrality analysis.

Uses GDS (Graph Data Science) as the primary engine with automatic fallback
to pure Cypher when GDS is unavailable. Results are cached in Redis.

When Neo4j is unavailable, gracefully degrades and returns empty results.
"""

import asyncio
import json
import logging
import re
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_CACHE_TTL = 3600  # seconds
_GDS_GRAPH = "__analytics_projection__"


class GraphAnalytics:
    """Graph analytics: community detection, similarity, centrality.

    GDS-first with Cypher fallback.

    Args:
        neo4j_config: {uri, user, password} Neo4j connection settings
        redis_client: Optional Redis client for caching results
    """

    def __init__(self, neo4j_config: Dict[str, Any], redis_client: Any = None):
        self._uri = neo4j_config.get("uri", "bolt://localhost:7687")
        self._user = neo4j_config.get("user", "neo4j")
        self._password = neo4j_config.get("password", "neo4j")
        self._redis = redis_client
        self._driver: Any = None
        self._gds_available: Optional[bool] = None

    # ------------------------------------------------------------------
    # Neo4j driver lifecycle
    # ------------------------------------------------------------------

    def _get_driver(self) -> Any:
        if self._driver is not None:
            return self._driver
        from neo4j import GraphDatabase
        self._driver = GraphDatabase.driver(
            self._uri,
            auth=(self._user, self._password),
        )
        return self._driver

    async def _run_cypher(self, query: str, params: dict = None) -> List[Dict]:
        driver = self._driver or self._get_driver()
        def _exec():
            with driver.session() as session:
                result = session.run(query, parameters=params or {})
                return [dict(record) for record in result]
        return await asyncio.get_event_loop().run_in_executor(None, _exec)

    def _check_gds(self) -> bool:
        """Check if GDS plugin is available."""
        if self._gds_available is not None:
            return self._gds_available
        driver = self._driver or self._get_driver()
        try:
            with driver.session() as session:
                session.run("RETURN gds.version()")
                self._gds_available = True
        except Exception:
            self._gds_available = False
        return self._gds_available

    # ------------------------------------------------------------------
    # GDS helpers
    # ------------------------------------------------------------------

    def _gds_project(self, namespace: str) -> None:
        """Project the subgraph for a namespace into GDS memory."""
        driver = self._driver or self._get_driver()
        with driver.session() as session:
            try:
                session.run(f"CALL gds.graph.drop('{_GDS_GRAPH}', false)")
            except Exception:
                pass
            session.run(
                f"CALL gds.graph.project.cypher('{_GDS_GRAPH}', "
                f"'MATCH (n {{namespace: \"{namespace}\"}}) RETURN toInteger(id(n)) AS id', "
                f"'MATCH (a)-[r]->(b) "
                f"WHERE a.namespace = \"{namespace}\" AND b.namespace = \"{namespace}\" "
                f"RETURN toInteger(id(a)) AS source, toInteger(id(b)) AS target, type(r) AS type')"
            )

    def _gds_drop(self) -> None:
        driver = self._driver or self._get_driver()
        with driver.session() as session:
            try:
                session.run(f"CALL gds.graph.drop('{_GDS_GRAPH}', false)")
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Cache helpers
    # ------------------------------------------------------------------

    def _cache_key(self, algorithm: str, namespace: str) -> str:
        return f"graph_analytics:{algorithm}:{namespace}"

    async def _get_cached(self, key: str) -> Optional[List[Dict]]:
        if self._redis is None:
            return None
        try:
            raw = await self._redis.get(key)
            if raw is not None:
                return json.loads(raw)
        except Exception as exc:
            logger.debug("Cache read failed for %s: %s", key, exc)
        return None

    async def _set_cached(self, key: str, data: List[Dict]) -> None:
        if self._redis is None:
            return
        try:
            await self._redis.setex(key, _CACHE_TTL, json.dumps(data, ensure_ascii=False))
        except Exception as exc:
            logger.debug("Cache write failed for %s: %s", key, exc)

    # ------------------------------------------------------------------
    # Public API — Community Detection
    # ------------------------------------------------------------------

    async def detect_communities(
        self,
        namespace: str,
        algorithm: str = "label_propagation",
    ) -> List[Dict]:
        """Detect communities using label propagation.

        Tries GDS first, falls back to Cypher.

        Returns:
            [{"community_id": int, "nodes": [str, ...], "size": int}, ...]
        """
        cache_key = self._cache_key("communities", namespace)
        cached = await self._get_cached(cache_key)
        if cached is not None:
            return cached

        # GDS path
        if self._check_gds():
            try:
                results = await self._detect_communities_gds(namespace)
                await self._set_cached(cache_key, results)
                return results
            except Exception as exc:
                logger.info("GDS community detection failed, falling back to Cypher: %s", exc)

        # Cypher fallback
        return await self._detect_communities_cypher(namespace)

    async def _detect_communities_gds(self, namespace: str) -> List[Dict]:
        self._gds_project(namespace)
        try:
            driver = self._driver or self._get_driver()
            with driver.session() as session:
                records = session.run(
                    f"CALL gds.labelPropagation.stream('{_GDS_GRAPH}') "
                    f"YIELD nodeId, communityId "
                    f"RETURN gds.util.asNode(nodeId).name AS name, communityId"
                ).data()
                node_map: Dict[int, List[str]] = {}
                for row in records:
                    name = row.get("name")
                    cid = row.get("communityId")
                    if name and cid is not None:
                        cid = int(cid)
                        node_map.setdefault(cid, []).append(name)
                return [
                    {"community_id": cid, "nodes": nodes, "size": len(nodes)}
                    for cid, nodes in node_map.items()
                    if len(nodes) > 1
                ]
        finally:
            self._gds_drop()

    async def _detect_communities_cypher(self, namespace: str) -> List[Dict]:
        try:
            await self._run_cypher(
                "MATCH (n) WHERE n.namespace = $ns SET n.community_id = elementId(n)",
                params={"ns": namespace},
            )
            for _ in range(5):
                await self._run_cypher(
                    "MATCH (n)-[r]-(m) "
                    "WHERE n.namespace = $ns AND m.namespace = $ns "
                    "WITH n, collect(DISTINCT m.community_id) AS neighbor_communities "
                    "WITH n, neighbor_communities, "
                    "  reduce(min_id = neighbor_communities[0], id IN neighbor_communities | "
                    "    CASE WHEN id < min_id THEN id ELSE min_id END) AS smallest "
                    "SET n.community_id = smallest",
                    params={"ns": namespace},
                )
            records = await self._run_cypher(
                "MATCH (n) WHERE n.namespace = $ns AND n.community_id IS NOT NULL "
                "WITH n.community_id AS cid, collect(n.name) AS nodes, count(n) AS size "
                "WHERE size > 1 "
                "RETURN cid, nodes, size ORDER BY size DESC",
                params={"ns": namespace},
            )
            results = [
                {"community_id": int(row["cid"]), "nodes": row["nodes"], "size": int(row["size"])}
                for row in records
            ]
            return results
        except Exception as exc:
            logger.warning("Community detection failed for '%s': %s", namespace, exc)
            return []

    # ------------------------------------------------------------------
    # Public API — Similarity (Jaccard)
    # ------------------------------------------------------------------

    async def compute_similarity(
        self,
        namespace: str,
        threshold: float = 0.5,
    ) -> List[Dict]:
        """Compute node-to-node Jaccard similarity.

        Tries GDS first, falls back to Cypher.

        Returns:
            [{"node1": str, "node2": str, "similarity": float}, ...]
        """
        cache_key = self._cache_key("similarity", namespace)
        cached = await self._get_cached(cache_key)
        if cached is not None:
            return cached

        # GDS path
        if self._check_gds():
            try:
                results = await self._compute_similarity_gds(namespace, threshold)
                await self._set_cached(cache_key, results)
                return results
            except Exception as exc:
                logger.info("GDS similarity failed, falling back to Cypher: %s", exc)

        # Cypher fallback
        return await self._compute_similarity_cypher(namespace, threshold)

    async def _compute_similarity_gds(self, namespace: str, threshold: float) -> List[Dict]:
        self._gds_project(namespace)
        try:
            driver = self._driver or self._get_driver()
            with driver.session() as session:
                session.run(
                    f"CALL gds.nodeSimilarity.stream('{_GDS_GRAPH}', "
                    f"{{similarityThreshold: {threshold}}}) "
                    f"YIELD node1, node2, similarity"
                )
                records = session.run(
                    f"CALL gds.nodeSimilarity.stream('{_GDS_GRAPH}', "
                    f"{{similarityThreshold: {threshold}}}) "
                    f"YIELD node1, node2, similarity "
                    f"RETURN gds.util.asNode(node1).name AS node1, "
                    f"  gds.util.asNode(node2).name AS node2, similarity "
                    f"ORDER BY similarity DESC"
                ).data()
                results = [
                    {
                        "node1": row["node1"],
                        "node2": row["node2"],
                        "similarity": round(float(row["similarity"]), 4),
                    }
                    for row in records
                ]
                # Write back SIMILAR_TO relationships
                try:
                    session.run(
                        "MATCH (a)-[r:SIMILAR_TO]->(b) WHERE a.namespace = $ns DELETE r",
                        ns=namespace,
                    )
                    for r in results[:50]:
                        session.run(
                            "MATCH (a {name: $n1, namespace: $ns}), (b {name: $n2, namespace: $ns}) "
                            "MERGE (a)-[:SIMILAR_TO {score: $sim}]->(b)",
                            ns=namespace, n1=r["node1"], n2=r["node2"], sim=r["similarity"],
                        )
                except Exception as exc:
                    logger.debug("SIMILAR_TO write-back failed: %s", exc)
                return results
        finally:
            self._gds_drop()

    async def _compute_similarity_cypher(self, namespace: str, threshold: float) -> List[Dict]:
        try:
            records = await self._run_cypher(
                "MATCH (a)-[r1]-(common)-[r2]-(b) "
                "WHERE a.namespace = $ns AND b.namespace = $ns "
                "  AND a.name < b.name "
                "WITH a, b, count(DISTINCT common) AS shared "
                "MATCH (a)-[r1]-() "
                "WITH a, b, shared, count(DISTINCT r1) AS deg_a "
                "MATCH (b)-[r2]-() "
                "WITH a, b, shared, deg_a, count(DISTINCT r2) AS deg_b "
                "WITH a, b, toFloat(shared) / (deg_a + deg_b - shared) AS similarity "
                "WHERE similarity >= $threshold "
                "RETURN a.name AS node1, b.name AS node2, similarity "
                "ORDER BY similarity DESC",
                params={"ns": namespace, "threshold": threshold},
            )
            results = [
                {
                    "node1": row["node1"],
                    "node2": row["node2"],
                    "similarity": round(float(row["similarity"]), 4),
                }
                for row in records
            ]
            try:
                await self._run_cypher(
                    "MATCH (a)-[r:SIMILAR_TO]->(b) WHERE a.namespace = $ns DELETE r",
                    params={"ns": namespace},
                )
                for r in results:
                    await self._run_cypher(
                        "MATCH (a {name: $n1}), (b {name: $n2}) "
                        "WHERE a.namespace = $ns AND b.namespace = $ns "
                        "MERGE (a)-[:SIMILAR_TO {score: $sim}]->(b)",
                        params={"ns": namespace, "n1": r["node1"],
                                "n2": r["node2"], "sim": r["similarity"]},
                    )
            except Exception as exc:
                logger.debug("SIMILAR_TO write-back failed: %s", exc)
            return results
        except Exception as exc:
            logger.warning("Similarity computation failed for '%s': %s", namespace, exc)
            return []

    # ------------------------------------------------------------------
    # Public API — Centrality (Degree / PageRank)
    # ------------------------------------------------------------------

    async def compute_centrality(
        self,
        namespace: str,
        algorithm: str = "degree",
    ) -> List[Dict]:
        """Compute node centrality.

        Tries GDS first, falls back to Cypher.

        Returns:
            [{"node": str, "score": float, "label": str}, ...]
        """
        cache_key = self._cache_key(f"centrality_{algorithm}", namespace)
        cached = await self._get_cached(cache_key)
        if cached is not None:
            return cached

        # GDS path
        if self._check_gds():
            try:
                results = await self._compute_centrality_gds(namespace, algorithm)
                await self._set_cached(cache_key, results)
                return results
            except Exception as exc:
                logger.info("GDS centrality failed, falling back to Cypher: %s", exc)

        # Cypher fallback
        return await self._compute_centrality_cypher(namespace, algorithm)

    async def _compute_centrality_gds(self, namespace: str, algorithm: str) -> List[Dict]:
        self._gds_project(namespace)
        try:
            driver = self._driver or self._get_driver()
            if algorithm == "degree":
                gds_proc = "gds.degree.stream"
            else:
                gds_proc = "gds.pageRank.stream"
            with driver.session() as session:
                records = session.run(
                    f"CALL {gds_proc}('{_GDS_GRAPH}') "
                    f"YIELD nodeId, score "
                    f"RETURN gds.util.asNode(nodeId).name AS node, score "
                    f"ORDER BY score DESC"
                ).data()
                results = [
                    {
                        "node": row["node"],
                        "score": float(row["score"]) if row.get("score") is not None else 0.0,
                        "label": "Entity",
                    }
                    for row in records
                    if row.get("node") is not None
                ]
                # Write back via Cypher
                for r in results[:200]:
                    session.run(
                        "MATCH (n {name: $name, namespace: $ns}) "
                        "SET n.centrality_score = $score",
                        ns=namespace, name=r["node"], score=r["score"],
                    )
                return results
        finally:
            self._gds_drop()

    async def _compute_centrality_cypher(self, namespace: str, algorithm: str) -> List[Dict]:
        try:
            if algorithm == "pagerank":
                records = await self._run_cypher(
                    "MATCH (n) WHERE n.namespace = $ns "
                    "OPTIONAL MATCH (n)-[r]-() "
                    "WITH n, count(r) AS degree "
                    "WITH n, degree, "
                    "  CASE WHEN max(degree) > 0 "
                    "    THEN toFloat(degree) / max(degree) "
                    "    ELSE 0.0 END AS normalized_score "
                    "SET n.pagerank_score = normalized_score "
                    "RETURN n.name AS node, normalized_score AS score, "
                    "  labels(n) AS labels ORDER BY score DESC",
                    params={"ns": namespace},
                )
            else:
                records = await self._run_cypher(
                    "MATCH (n) WHERE n.namespace = $ns "
                    "OPTIONAL MATCH (n)-[r]-() "
                    "WITH n, count(r) AS degree "
                    "SET n.degree_score = toFloat(degree) "
                    "RETURN n.name AS node, toFloat(degree) AS score, "
                    "  labels(n) AS labels ORDER BY score DESC",
                    params={"ns": namespace},
                )
            results = [
                {
                    "node": row["node"],
                    "score": float(row["score"]),
                    "label": row["labels"][0] if row.get("labels") else "Unknown",
                }
                for row in records
                if row.get("node") is not None
            ]
            return results
        except Exception as exc:
            logger.warning("Centrality computation failed for '%s': %s", namespace, exc)
            return []

    # ------------------------------------------------------------------
    # Cleanup
    # ------------------------------------------------------------------

    def close(self) -> None:
        if self._driver is not None:
            try:
                self._driver.close()
            except Exception:
                pass
            self._driver = None
