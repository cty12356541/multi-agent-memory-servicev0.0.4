"""
Neo4j 图存储

实现长期记忆的知识图谱存储
"""

import logging
import re
import time
import uuid
import json
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
import asyncio

from memory_service.stores.base import BaseGraphStore, HealthCheckResult
from memory_service.core.exceptions import BackendUnavailableError


logger = logging.getLogger(__name__)

_SAFE_LABEL_RE = re.compile(r'^[\w][\w]*$', re.UNICODE)
# \w matches [A-Za-z0-9_] plus Unicode letters (Chinese etc.)


def _sanitize_label(label: str) -> str:
    """Sanitize a Cypher label/rel_type to prevent injection."""
    if not _SAFE_LABEL_RE.match(label):
        raise ValueError(f"Invalid Cypher label/rel_type: {label!r}")
    return label


class Neo4jGraphStore(BaseGraphStore):
    """
    Neo4j 图存储

    特性:
    - 连接池管理
    - 自动重连
    - 内存回退
    - 节点和关系操作
    - Cypher 查询支持
    - 路径查找
    - 图遍历优化
    - 健康检查
    - 指标收集
    """

    # 类级别的共享驱动
    _shared_driver = None
    _shared_connected = False
    _shared_lock = asyncio.Lock()
    _connect_retry_backoff_seconds = 30.0
    _fallback_notice_interval_seconds = 60.0
    _next_connect_retry_ts = 0.0
    _last_connect_error_log_ts = 0.0
    _last_connect_error_message = ""
    _last_fallback_notice_ts = 0.0

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)

        # Neo4j 配置
        self.uri = config.get("uri", "bolt://localhost:7687")
        self.user = config.get("user", "neo4j")
        self.password = config.get("password", "neo4j")
        self.database = config.get("database", "neo4j")
        self.max_connection_lifetime = config.get("max_connection_lifetime", 3600)
        self.max_connection_pool_size = config.get("max_connection_pool_size", 50)
        self.connection_acquisition_timeout = config.get("connection_acquisition_timeout", 60)
        self.connection_timeout = config.get("connection_timeout", 30)

        # 内部状态
        self._driver = None
        self._nodes: Dict[str, Dict[str, Any]] = {}  # {node_id: {labels, properties}}
        self._relationships: List[Dict[str, Any]] = []  # [{from_node, to_node, type, properties}]

    async def _ensure_connection(self) -> None:
        """确保 Neo4j 连接已建立"""
        if self._is_connected and self._driver is not None:
            return

        if self._is_connected and self._driver is None:
            now = time.monotonic()
            if now < Neo4jGraphStore._next_connect_retry_ts:
                return

        async with self._shared_lock:
            # 双重检查
            if self._is_connected and self._driver is not None:
                return
            if self._is_connected and self._driver is None:
                now = time.monotonic()
                if now < Neo4jGraphStore._next_connect_retry_ts:
                    return

            try:
                from neo4j import AsyncGraphDatabase

                # 如果共享驱动不存在或未连接,创建新驱动
                if not Neo4jGraphStore._shared_connected or Neo4jGraphStore._shared_driver is None:
                    Neo4jGraphStore._shared_driver = AsyncGraphDatabase.driver(
                        self.uri,
                        auth=(self.user, self.password),
                        max_connection_lifetime=self.max_connection_lifetime,
                        max_connection_pool_size=self.max_connection_pool_size,
                        connection_acquisition_timeout=self.connection_acquisition_timeout,
                        connection_timeout=self.connection_timeout,
                    )

                    # 测试连接
                    async with Neo4jGraphStore._shared_driver.session(database=self.database) as session:
                        await session.run("RETURN 1")

                    Neo4jGraphStore._shared_connected = True

                    logger.info("Connected to Neo4j at %s", self.uri)

                self._driver = Neo4jGraphStore._shared_driver
                self._is_connected = True

            except Exception as e:
                now = time.monotonic()
                err_msg = str(e)
                should_log = (
                    (now - Neo4jGraphStore._last_connect_error_log_ts) >= Neo4jGraphStore._fallback_notice_interval_seconds
                    or err_msg != Neo4jGraphStore._last_connect_error_message
                )
                if should_log:
                    logger.warning(
                        "Neo4j connection failed (entering fallback, retry in %.0fs): %s",
                        Neo4jGraphStore._connect_retry_backoff_seconds,
                        e,
                    )
                    Neo4jGraphStore._last_connect_error_log_ts = now
                    Neo4jGraphStore._last_connect_error_message = err_msg
                self._metrics.connection_errors += 1
                self._is_connected = True
                self._driver = None
                Neo4jGraphStore._shared_connected = False
                Neo4jGraphStore._next_connect_retry_ts = now + Neo4jGraphStore._connect_retry_backoff_seconds

    async def health_check(self) -> HealthCheckResult:
        """执行健康检查"""
        start_time = time.time()

        if not self._is_connected:
            try:
                await self._ensure_connection()
            except Exception as e:
                return HealthCheckResult(
                    healthy=False,
                    latency_ms=0,
                    message=f"Connection failed: {e}",
                    details={"fallback": "using in-memory"}
                )

        if self._driver is None:
            # 使用内存回退
            return HealthCheckResult(
                healthy=True,
                latency_ms=(time.time() - start_time) * 1000,
                message="Using in-memory fallback",
                details={
                    "node_count": len(self._nodes),
                    "relationship_count": len(self._relationships)
                }
            )

        try:
            async with self._driver.session(database=self.database) as session:
                result = await session.run("RETURN 1")
                await result.consume()

            latency_ms = (time.time() - start_time) * 1000

            # 获取数据库信息
            try:
                async with self._driver.session(database=self.database) as session:
                    result = await session.run("MATCH (n) RETURN count(n) as node_count")
                    record = await result.single()
                    node_count = record["node_count"] if record else 0

                    result = await session.run("MATCH ()-[r]->() RETURN count(r) as rel_count")
                    record = await result.single()
                    rel_count = record["rel_count"] if record else 0
            except Exception:
                node_count = 0
                rel_count = 0

            return HealthCheckResult(
                healthy=True,
                latency_ms=latency_ms,
                message="OK",
                details={
                    "uri": self.uri,
                    "database": self.database,
                    "node_count": node_count,
                    "relationship_count": rel_count,
                }
            )

        except Exception as e:
            return HealthCheckResult(
                healthy=False,
                latency_ms=(time.time() - start_time) * 1000,
                message=f"Health check failed: {e}",
                details={"fallback": "using in-memory"}
            )

    async def create_node(
        self,
        label: str,
        properties: Dict[str, Any]
    ) -> str:
        """
        创建节点

        Args:
            label: 节点标签
            properties: 节点属性

        Returns:
            str: 节点 ID
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            # Ensure node_id exists
            if "node_id" not in properties:
                properties["node_id"] = f"node_{uuid.uuid4().hex[:12]}"

            node_id = properties["node_id"]

            # Sanitize label to prevent Cypher injection
            label = _sanitize_label(label)

            # Build merge_props (used by both driver and fallback paths)
            merge_props = {k: v for k, v in properties.items()}
            merge_props["_last_updated"] = datetime.now(timezone.utc).isoformat()
            if "mem_id" in properties:
                merge_props["_source_mem_id"] = properties["mem_id"]

            if self._driver is not None:
                async with self._driver.session(database=self.database) as session:
                    # MERGE by name+namespace to avoid duplicates, then set all properties
                    props_str = ", ".join([f"{k}: ${k}" for k in merge_props.keys()])
                    cypher = f"MERGE (n:{label} {{name: $name, namespace: $namespace}}) SET n += {{{props_str}}} RETURN n.node_id as node_id"

                    result = await session.run(cypher, **merge_props)
                    record = await result.single()
                    node_id = record["node_id"] if record else node_id

                self._record_operation(True, (time.time() - start_time) * 1000)
                return node_id

            # 内存回退 — check for existing node by name+namespace
            existing_key = None
            for nid, ndata in self._nodes.items():
                props = ndata.get("properties", {})
                if props.get("name") == properties.get("name") and props.get("namespace") == properties.get("namespace"):
                    existing_key = nid
                    break
            if existing_key:
                self._nodes[existing_key]["properties"].update(merge_props)
                node_id = existing_key
            else:
                self._nodes[node_id] = {
                    "labels": [label],
                    "properties": merge_props,
                }
            self._record_operation(True, (time.time() - start_time) * 1000)
            return node_id

        except Exception as e:
            logger.error(f"Error creating node with label {label}: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to create node in Neo4j: {e}")

    async def create_relationship(
        self,
        from_node: str,
        to_node: str,
        rel_type: str,
        properties: Dict[str, Any]
    ) -> bool:
        """
        创建关系

        Args:
            from_node: 起始节点 ID
            to_node: 目标节点 ID
            rel_type: 关系类型
            properties: 关系属性

        Returns:
            bool: 是否成功
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            # Sanitize rel_type to prevent Cypher injection
            rel_type = _sanitize_label(rel_type)

            # 确保 rel_id 存在
            if "rel_id" not in properties:
                properties["rel_id"] = f"rel_{uuid.uuid4().hex[:12]}"

            if self._driver is not None:
                async with self._driver.session(database=self.database) as session:
                    # MERGE relationship to avoid duplicates
                    rel_props = dict(properties)
                    rel_props["_last_updated"] = datetime.now(timezone.utc).isoformat()
                    props_str = ", ".join([f"{k}: ${k}" for k in rel_props.keys()])
                    cypher = f"""
                        MATCH (from {{node_id: $from_node_id}})
                        MATCH (to {{node_id: $to_node_id}})
                        MERGE (from)-[r:{rel_type}]->(to)
                        SET r += {{{props_str}}}
                        RETURN r.rel_id as rel_id
                    """

                    params = {
                        "from_node_id": from_node,
                        "to_node_id": to_node,
                        **rel_props
                    }

                    result = await session.run(cypher, **params)
                    await result.consume()

                self._record_operation(True, (time.time() - start_time) * 1000)
                return True

            # 内存回退
            self._relationships.append({
                "from_node": from_node,
                "to_node": to_node,
                "type": rel_type,
                "properties": properties,
            })
            self._record_operation(True, (time.time() - start_time) * 1000)
            return True

        except Exception as e:
            logger.error(f"Error creating relationship {from_node} -> {to_node}: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to create relationship in Neo4j: {e}")

    async def batch_create_nodes(
        self,
        nodes: List[Dict[str, Any]],
        default_label: str = "Entity",
    ) -> Dict[str, str]:
        """
        Batch-create nodes using UNWIND for a single Cypher round-trip.

        Args:
            nodes: List of dicts, each with keys:
                   - "label" (str, optional): Node label, defaults to default_label.
                   - "properties" (dict): Node properties.  Must include "name" and "namespace".
            default_label: Fallback label when node dict lacks "label".

        Returns:
            Dict mapping entity_name -> node_id for successfully created nodes.
        """
        start_time = time.time()
        name_to_id: Dict[str, str] = {}

        if not nodes:
            return name_to_id

        try:
            await self._ensure_connection()

            # Prepare batch data
            batch_data = []
            for node in nodes:
                label = _sanitize_label(node.get("label", default_label))
                props = dict(node.get("properties", {}))
                if "node_id" not in props:
                    props["node_id"] = f"node_{uuid.uuid4().hex[:12]}"
                props["_last_updated"] = datetime.now(timezone.utc).isoformat()
                if "mem_id" in node.get("properties", {}):
                    props["_source_mem_id"] = node["properties"]["mem_id"]
                batch_data.append({
                    "label": label,
                    "props": props,
                    "name": props.get("name", ""),
                    "namespace": props.get("namespace", ""),
                    "node_id": props["node_id"],
                })

            if self._driver is not None:
                # Group by label for efficient UNWIND
                by_label: Dict[str, list] = {}
                for item in batch_data:
                    by_label.setdefault(item["label"], []).append(item)

                for label, items in by_label.items():
                    safe_label = _sanitize_label(label)
                    cypher = f"""
                        UNWIND $batch AS row
                        MERGE (n:{safe_label} {{name: row.name, namespace: row.namespace}})
                        SET n += row.props
                        RETURN n.name AS name, n.node_id AS node_id
                    """
                    async with self._driver.session(database=self.database) as session:
                        result = await session.run(cypher, batch=items)
                        records = await result.data()
                        for rec in records:
                            if rec.get("name"):
                                name_to_id[rec["name"]] = rec["node_id"]

                self._record_operation(True, (time.time() - start_time) * 1000)
                return name_to_id

            # Memory fallback
            for item in batch_data:
                existing_key = None
                for nid, ndata in self._nodes.items():
                    p = ndata.get("properties", {})
                    if p.get("name") == item["name"] and p.get("namespace") == item["namespace"]:
                        existing_key = nid
                        break
                if existing_key:
                    self._nodes[existing_key]["properties"].update(item["props"])
                    name_to_id[item["name"]] = existing_key
                else:
                    self._nodes[item["node_id"]] = {
                        "labels": [item["label"]],
                        "properties": item["props"],
                    }
                    name_to_id[item["name"]] = item["node_id"]

            self._record_operation(True, (time.time() - start_time) * 1000)
            return name_to_id

        except Exception as e:
            logger.error(f"Error in batch_create_nodes: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            return name_to_id

    async def batch_create_relationships(
        self,
        relationships: List[Dict[str, Any]],
    ) -> int:
        """
        Batch-create relationships using UNWIND for a single Cypher round-trip.

        Args:
            relationships: List of dicts, each with keys:
                           - "from_node" (str): Source node_id or name.
                           - "to_node" (str): Target node_id or name.
                           - "rel_type" (str): Relationship type.
                           - "properties" (dict, optional): Relationship properties.

        Returns:
            int: Number of relationships created.
        """
        start_time = time.time()

        if not relationships:
            return 0

        try:
            await self._ensure_connection()

            batch_data = []
            for rel in relationships:
                rel_type = _sanitize_label(rel.get("rel_type", "RELATED_TO"))
                props = dict(rel.get("properties", {}))
                if "rel_id" not in props:
                    props["rel_id"] = f"rel_{uuid.uuid4().hex[:12]}"
                props["_last_updated"] = datetime.now(timezone.utc).isoformat()
                batch_data.append({
                    "from_node": rel["from_node"],
                    "to_node": rel["to_node"],
                    "rel_type": rel_type,
                    "props": props,
                })

            if self._driver is not None:
                created = 0
                # Group by rel_type for efficient UNWIND
                by_type: Dict[str, list] = {}
                for item in batch_data:
                    by_type.setdefault(item["rel_type"], []).append(item)

                for rel_type, items in by_type.items():
                    safe_type = _sanitize_label(rel_type)
                    cypher = f"""
                        UNWIND $batch AS row
                        MATCH (from {{node_id: row.from_node}})
                        MATCH (to {{node_id: row.to_node}})
                        MERGE (from)-[r:{safe_type}]->(to)
                        SET r += row.props
                        RETURN r.rel_id AS rel_id
                    """
                    async with self._driver.session(database=self.database) as session:
                        result = await session.run(cypher, batch=items)
                        records = await result.data()
                        created += len(records)

                self._record_operation(True, (time.time() - start_time) * 1000)
                return created

            # Memory fallback
            for item in batch_data:
                self._relationships.append({
                    "from_node": item["from_node"],
                    "to_node": item["to_node"],
                    "type": item["rel_type"],
                    "properties": item["props"],
                })
            self._record_operation(True, (time.time() - start_time) * 1000)
            return len(batch_data)

        except Exception as e:
            logger.error(f"Error in batch_create_relationships: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            return 0

    async def merge_entity_properties(
        self,
        entity_name: str,
        namespace: str,
        properties: Dict[str, Any],
        label: str = "Entity",
    ) -> bool:
        """
        Merge properties onto an existing entity node by name+namespace.
        Uses SET n += $props to add/update properties without removing existing ones.

        Args:
            entity_name: Name of the entity to find
            namespace: Namespace for disambiguation
            properties: Properties to merge
            label: Node label (default "Entity")

        Returns:
            bool: True if merge succeeded
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            # Sanitize label to prevent Cypher injection
            label = _sanitize_label(label)

            props = dict(properties)
            props["_last_updated"] = datetime.now(timezone.utc).isoformat()

            if self._driver is not None:
                async with self._driver.session(database=self.database) as session:
                    cypher = f"""
                        MATCH (n:{label} {{name: $name, namespace: $namespace}})
                        SET n += $props
                        RETURN n.name as name
                    """
                    result = await session.run(cypher, name=entity_name, namespace=namespace, props=props)
                    record = await result.single()

                self._record_operation(True, (time.time() - start_time) * 1000)
                return record is not None

            # 内存回退
            for nid, ndata in self._nodes.items():
                node_props = ndata.get("properties", {})
                if node_props.get("name") == entity_name and node_props.get("namespace") == namespace:
                    ndata["properties"].update(props)
                    self._record_operation(True, (time.time() - start_time) * 1000)
                    return True

            self._record_operation(True, (time.time() - start_time) * 1000)
            return False

        except Exception as e:
            logger.error(f"Error merging properties for {entity_name}: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to merge entity properties in Neo4j: {e}")

    async def delete_relationships_by_source(self, mem_id: str, namespace: str) -> int:
        """
        Delete all relationships tagged with _source_mem_id = mem_id within a namespace.
        Also removes orphaned nodes that have no remaining relationships.

        Args:
            mem_id: Source memory ID
            namespace: Namespace scope

        Returns:
            int: Number of relationships deleted
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            if self._driver is not None:
                deleted = 0

                # Step 1: Delete relationships with _source_mem_id in the given namespace
                async with self._driver.session(database=self.database) as session:
                    result = await session.run(
                        """
                        MATCH (from)-[r {_source_mem_id: $mem_id}]->(to)
                        WHERE from.namespace = $ns
                        DELETE r
                        RETURN count(r) AS cnt
                        """,
                        mem_id=mem_id,
                        ns=namespace,
                    )
                    record = await result.single()
                    deleted = record["cnt"] if record else 0

                logger.info(
                    "Deleted %d relationships for mem_id=%s ns=%s",
                    deleted, mem_id, namespace,
                )

                # Step 2: Orphan cleanup — remove nodes with no remaining relationships
                async with self._driver.session(database=self.database) as session:
                    result = await session.run(
                        """
                        MATCH (n {namespace: $ns})
                        WHERE NOT (n)--()
                        DELETE n
                        RETURN count(n) AS orphan_cleaned
                        """,
                        ns=namespace,
                    )
                    orphan_record = await result.single()
                    orphan_cleaned = orphan_record["orphan_cleaned"] if orphan_record else 0

                if orphan_cleaned > 0:
                    logger.info(
                        "Cleaned %d orphaned nodes in ns=%s",
                        orphan_cleaned, namespace,
                    )

                self._record_operation(True, (time.time() - start_time) * 1000)
                return deleted

            # Memory fallback
            original_count = len(self._relationships)
            self._relationships = [
                rel for rel in self._relationships
                if not (
                    rel.get("properties", {}).get("_source_mem_id") == mem_id
                    and rel.get("properties", {}).get("namespace") == namespace
                )
            ]
            deleted = original_count - len(self._relationships)

            # Orphan cleanup in memory
            connected_nodes = set()
            for rel in self._relationships:
                connected_nodes.add(rel["from_node"])
                connected_nodes.add(rel["to_node"])

            orphan_ids = [
                nid for nid, ndata in self._nodes.items()
                if ndata.get("properties", {}).get("namespace") == namespace
                and nid not in connected_nodes
            ]
            for nid in orphan_ids:
                del self._nodes[nid]

            if deleted > 0:
                logger.info(
                    "Deleted %d relationships (memory fallback) for mem_id=%s ns=%s",
                    deleted, mem_id, namespace,
                )

            self._record_operation(True, (time.time() - start_time) * 1000)
            return deleted

        except Exception as e:
            logger.error(
                "Error deleting relationships by source: %s", e,
            )
            self._record_operation(False, (time.time() - start_time) * 1000)
            return 0

    async def delete_node(self, node_id: str) -> bool:
        """
        Delete a node by node_id using DETACH DELETE.

        Args:
            node_id: Node ID to delete

        Returns:
            bool: True if node was deleted
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            if self._driver is not None:
                async with self._driver.session(database=self.database) as session:
                    result = await session.run(
                        """
                        MATCH (n {node_id: $node_id})
                        DETACH DELETE n
                        RETURN count(n) AS cnt
                        """,
                        node_id=node_id,
                    )
                    record = await result.single()
                    cnt = record["cnt"] if record else 0

                logger.info(
                    "Deleted node %s (count=%d)", node_id, cnt,
                )
                self._record_operation(True, (time.time() - start_time) * 1000)
                return cnt > 0

            # Memory fallback
            if node_id in self._nodes:
                del self._nodes[node_id]
                # Remove relationships referencing this node
                self._relationships = [
                    rel for rel in self._relationships
                    if rel["from_node"] != node_id and rel["to_node"] != node_id
                ]
                logger.info(
                    "Deleted node %s (memory fallback)", node_id,
                )
                self._record_operation(True, (time.time() - start_time) * 1000)
                return True

            self._record_operation(True, (time.time() - start_time) * 1000)
            return False

        except Exception as e:
            logger.error("Error deleting node %s: %s", node_id, e)
            self._record_operation(False, (time.time() - start_time) * 1000)
            return False

    async def update_node_properties(self, node_id: str, properties: Dict[str, Any]) -> bool:
        """
        Update/merge properties on an existing node by node_id.

        Args:
            node_id: Node ID to update
            properties: Properties to merge

        Returns:
            bool: True if node was found and updated
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            props = dict(properties)
            props["_last_updated"] = datetime.now(timezone.utc).isoformat()

            if self._driver is not None:
                async with self._driver.session(database=self.database) as session:
                    result = await session.run(
                        """
                        MATCH (n {node_id: $node_id})
                        SET n += $props
                        RETURN n.node_id AS nid
                        """,
                        node_id=node_id,
                        props=props,
                    )
                    record = await result.single()

                logger.info(
                    "Updated node %s properties (found=%s)",
                    node_id, record is not None,
                )
                self._record_operation(True, (time.time() - start_time) * 1000)
                return record is not None

            # Memory fallback
            if node_id in self._nodes:
                self._nodes[node_id]["properties"].update(props)
                logger.info(
                    "Updated node %s properties (memory fallback)", node_id,
                )
                self._record_operation(True, (time.time() - start_time) * 1000)
                return True

            self._record_operation(True, (time.time() - start_time) * 1000)
            return False

        except Exception as e:
            logger.error("Error updating node %s: %s", node_id, e)
            self._record_operation(False, (time.time() - start_time) * 1000)
            return False

    async def find_nodes(
        self,
        label: Optional[str] = None,
        filters: Optional[Dict[str, Any]] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        查找节点

        Args:
            label: 节点标签
            filters: 属性过滤条件
            limit: 返回数量限制

        Returns:
            List[Dict]: 节点列表
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            # Sanitize label to prevent Cypher injection
            if label:
                label = _sanitize_label(label)

            if self._driver is not None:
                async with self._driver.session(database=self.database) as session:
                    # 构建 Cypher 查询
                    label_part = f":{label}" if label else ""
                    conditions = []
                    params = {}

                    if filters:
                        for key, value in filters.items():
                            param_key = f"param_{key}"
                            conditions.append(f"n.{key} = ${param_key}")
                            params[param_key] = value

                    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
                    cypher = (
                        f"MATCH (n{label_part}) {where_clause} "
                        "RETURN n.node_id AS node_id, labels(n) AS lbls, properties(n) AS props "
                        "LIMIT $limit"
                    )

                    params["limit"] = limit

                    result = await session.run(cypher, **params)
                    records = await result.data()

                    nodes = []
                    for record in records:
                        nodes.append({
                            "node_id": record.get("node_id"),
                            "labels": record.get("lbls", []),
                            "properties": record.get("props", {}),
                        })

                self._record_operation(True, (time.time() - start_time) * 1000)
                return nodes

            # 内存回退
            filtered_nodes = []

            for node_id, data in self._nodes.items():
                # 标签过滤
                if label and label not in data["labels"]:
                    continue

                # 属性过滤
                if filters:
                    match = True
                    for key, value in filters.items():
                        if data["properties"].get(key) != value:
                            match = False
                            break
                    if not match:
                        continue

                filtered_nodes.append({
                    "node_id": node_id,
                    "labels": data["labels"],
                    "properties": data["properties"],
                })

            self._record_operation(True, (time.time() - start_time) * 1000)
            return filtered_nodes[:limit]

        except Exception as e:
            logger.error(f"Error finding nodes: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to find nodes in Neo4j: {e}")

    async def find_relationships(
        self,
        node_id: str,
        rel_type: Optional[str] = None,
        direction: str = "outgoing",
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        查找节点的关系

        Args:
            node_id: 节点 ID
            rel_type: 关系类型(可选)
            direction: 方向 (outgoing, incoming, both)
            limit: 返回数量限制

        Returns:
            List[Dict]: 关系列表
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            # Sanitize rel_type to prevent Cypher injection
            if rel_type:
                rel_type = _sanitize_label(rel_type)

            if self._driver is not None:
                async with self._driver.session(database=self.database) as session:
                    # 构建 Cypher 查询
                    if direction == "outgoing":
                        pattern = f"(n)-[r{' :' + rel_type if rel_type else ''}]->(other)"
                    elif direction == "incoming":
                        pattern = f"(n)<-[r{' :' + rel_type if rel_type else ''}]-(other)"
                    else:  # both
                        pattern = f"(n)-[r{' :' + rel_type if rel_type else ''}]-(other)"

                    cypher = f"""
                        MATCH {pattern}
                        WHERE n.node_id = $node_id
                        RETURN n.node_id as from_node, other.node_id as to_node,
                               type(r) as type, properties(r) as properties
                        LIMIT $limit
                    """

                    result = await session.run(cypher, node_id=node_id, limit=limit)
                    records = await result.data()

                    relationships = [
                        {
                            "from_node": record["from_node"],
                            "to_node": record["to_node"],
                            "type": record["type"],
                            "properties": dict(record["properties"]) if record["properties"] else {},
                        }
                        for record in records
                    ]

                self._record_operation(True, (time.time() - start_time) * 1000)
                return relationships

            # 内存回退
            filtered_rels = []

            for rel in self._relationships:
                # 关系类型过滤
                if rel_type and rel["type"] != rel_type:
                    continue

                # 方向和节点过滤
                if direction == "outgoing":
                    if rel["from_node"] != node_id:
                        continue
                elif direction == "incoming":
                    if rel["to_node"] != node_id:
                        continue
                else:  # both
                    if rel["from_node"] != node_id and rel["to_node"] != node_id:
                        continue

                filtered_rels.append(rel)

            self._record_operation(True, (time.time() - start_time) * 1000)
            return filtered_rels[:limit]

        except Exception as e:
            logger.error(f"Error finding relationships for node {node_id}: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to find relationships in Neo4j: {e}")

    async def execute_cypher(
        self,
        cypher: str,
        params: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        执行 Cypher 查询

        Args:
            cypher: Cypher 语句
            params: 参数

        Returns:
            List[Dict]: 查询结果
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            if self._driver is not None:
                async with self._driver.session(database=self.database) as session:
                    result = await session.run(cypher, **(params or {}))
                    records = await result.data()

                self._record_operation(True, (time.time() - start_time) * 1000)
                return records

            # 内存回退 - 不支持 Cypher
            now = time.monotonic()
            if (now - Neo4jGraphStore._last_fallback_notice_ts) >= Neo4jGraphStore._fallback_notice_interval_seconds:
                logger.info("Neo4j in-memory fallback active: Cypher query execution is disabled")
                Neo4jGraphStore._last_fallback_notice_ts = now
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError("Cypher queries not supported with in-memory fallback")

        except Exception as e:
            if "Cypher queries not supported with in-memory fallback" not in str(e):
                logger.error(f"Error executing Cypher: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to execute Cypher in Neo4j: {e}")

    async def find_path(
        self,
        from_node: str,
        to_node: str,
        max_depth: int = 3
    ) -> Optional[List[Dict[str, Any]]]:
        """
        查找两节点间的路径

        Args:
            from_node: 起始节点 ID
            to_node: 目标节点 ID
            max_depth: 最大深度

        Returns:
            Optional[List[Dict]]: 路径节点列表
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            if self._driver is not None:
                async with self._driver.session(database=self.database) as session:
                    cypher = f"""
                        MATCH path = shortestPath(
                            (from {{node_id: $from_node}})-[*1..{max_depth}]-(to {{node_id: $to_node}})
                        )
                        RETURN [node in nodes(path) | node.node_id] as node_ids,
                               [rel in relationships(path) | type(rel)] as rel_types
                    """

                    result = await session.run(cypher, from_node=from_node, to_node=to_node)
                    record = await result.single()

                    if record:
                        node_ids = record["node_ids"]
                        rel_types = record["rel_types"]

                        # 构建路径
                        path = []
                        for i, node_id in enumerate(node_ids):
                            path.append({
                                "node_id": node_id,
                                "rel_type": rel_types[i] if i < len(rel_types) else None,
                            })

                        self._record_operation(True, (time.time() - start_time) * 1000)
                        return path

                self._record_operation(True, (time.time() - start_time) * 1000)
                return None

            # 内存回退 - 简单的 BFS 路径查找
            from collections import deque

            queue = deque([(from_node, [])])
            visited = {from_node}

            while queue:
                current, path = queue.popleft()

                if current == to_node:
                    self._record_operation(True, (time.time() - start_time) * 1000)
                    return path + [{"node_id": to_node, "rel_type": None}]

                if len(path) >= max_depth:
                    continue

                # 查找邻居
                for rel in self._relationships:
                    next_node = None
                    rel_type = None

                    if rel["from_node"] == current:
                        next_node = rel["to_node"]
                        rel_type = rel["type"]
                    elif rel["to_node"] == current:
                        next_node = rel["from_node"]
                        rel_type = rel["type"]

                    if next_node and next_node not in visited:
                        visited.add(next_node)
                        new_path = path + [{"node_id": current, "rel_type": rel_type}]
                        queue.append((next_node, new_path))

            self._record_operation(True, (time.time() - start_time) * 1000)
            return None

        except Exception as e:
            logger.error(f"Error finding path from {from_node} to {to_node}: {e}")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError(f"Failed to find path in Neo4j: {e}")

    async def find_community_nodes(
        self,
        node_name: str,
        namespace: str,
    ) -> List[Dict[str, Any]]:
        """Find all nodes in the same community as the given node.

        Uses the community_id property written by GDS Louvain algorithm.
        Falls back to empty list if community detection hasn't been run.

        Args:
            node_name: Name of the entity to look up
            namespace: Graph namespace for multi-tenancy

        Returns:
            List of node dicts with {name, labels, community_id, properties}
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            if self._driver is not None:
                async with self._driver.session(database=self.database) as session:
                    # Step 1: Get community_id for the target node
                    cypher_lookup = (
                        "MATCH (n {name: $name, namespace: $namespace}) "
                        "WHERE n.community_id IS NOT NULL "
                        "RETURN n.community_id AS cid LIMIT 1"
                    )
                    result = await session.run(
                        cypher_lookup, name=node_name, namespace=namespace,
                    )
                    record = await result.single()

                    if not record:
                        self._record_operation(True, (time.time() - start_time) * 1000)
                        return []

                    community_id = record["cid"]

                    # Step 2: Get all nodes with same community_id
                    cypher_community = (
                        "MATCH (n {namespace: $namespace}) "
                        "WHERE n.community_id = $cid AND n.name <> $name "
                        "RETURN n.name AS name, labels(n) AS labels, "
                        "       n.community_id AS community_id, properties(n) AS properties "
                        "LIMIT 50"
                    )
                    result = await session.run(
                        cypher_community,
                        namespace=namespace,
                        cid=community_id,
                        name=node_name,
                    )
                    records = await result.data()

                    nodes = [
                        {
                            "name": r["name"],
                            "labels": list(r["labels"]) if r["labels"] else [],
                            "community_id": r["community_id"],
                            "properties": dict(r["properties"]) if r["properties"] else {},
                        }
                        for r in records
                    ]

                self._record_operation(True, (time.time() - start_time) * 1000)
                return nodes

            # Memory fallback: no community data available
            self._record_operation(True, (time.time() - start_time) * 1000)
            return []

        except Exception as e:
            logger.warning("Error finding community nodes for '%s': %s", node_name, e)
            self._record_operation(False, (time.time() - start_time) * 1000)
            return []

    async def find_similar_nodes(
        self,
        node_name: str,
        namespace: str,
        top_k: int = 5,
    ) -> List[Dict[str, Any]]:
        """Find nodes similar to the given node using GDS similarity.

        Uses SIMILAR_TO relationships written by GDS nodeSimilarity algorithm.
        Falls back to neighbor-based similarity if GDS relationships are absent.

        Args:
            node_name: Name of the entity to look up
            namespace: Graph namespace
            top_k: Maximum similar nodes to return

        Returns:
            List of similar node dicts with {name, similarity, labels}
        """
        start_time = time.time()

        try:
            await self._ensure_connection()

            if self._driver is not None:
                async with self._driver.session(database=self.database) as session:
                    # Step 1: Try SIMILAR_TO relationships (from GDS nodeSimilarity)
                    cypher_similar = (
                        "MATCH (n {name: $name, namespace: $namespace})"
                        "MATCH (n)-[r:SIMILAR_TO]-(other {namespace: $namespace}) "
                        "RETURN other.name AS name, r.score AS similarity, "
                        "       labels(other) AS labels "
                        "ORDER BY r.score DESC LIMIT $top_k"
                    )
                    result = await session.run(
                        cypher_similar,
                        name=node_name,
                        namespace=namespace,
                        top_k=top_k,
                    )
                    records = await result.data()

                    if records:
                        nodes = [
                            {
                                "name": r["name"],
                                "similarity": float(r["similarity"]) if r["similarity"] else 0.0,
                                "labels": list(r["labels"]) if r["labels"] else [],
                            }
                            for r in records
                        ]
                        self._record_operation(True, (time.time() - start_time) * 1000)
                        return nodes

                    # Step 2: Fallback — neighbor-based similarity (shared connections)
                    cypher_fallback = (
                        "MATCH (n {name: $name, namespace: $namespace})-[r]-(shared {namespace: $namespace})"
                        "MATCH (shared)-[r2]-(other {namespace: $namespace})"
                        "WHERE other.name <> $name "
                        "  AND NOT (n)-[:SIMILAR_TO]-(other) "
                        "RETURN other.name AS name, "
                        "       count(DISTINCT shared) * 1.0 AS similarity, "
                        "       labels(other) AS labels "
                        "ORDER BY similarity DESC LIMIT $top_k"
                    )
                    result = await session.run(
                        cypher_fallback,
                        name=node_name,
                        namespace=namespace,
                        top_k=top_k,
                    )
                    records = await result.data()

                    nodes = [
                        {
                            "name": r["name"],
                            "similarity": float(r["similarity"]) if r["similarity"] else 0.0,
                            "labels": list(r["labels"]) if r["labels"] else [],
                        }
                        for r in records
                    ]

                self._record_operation(True, (time.time() - start_time) * 1000)
                return nodes

            # Memory fallback: no similarity data available
            self._record_operation(True, (time.time() - start_time) * 1000)
            return []

        except Exception as e:
            logger.warning("Error finding similar nodes for '%s': %s", node_name, e)
            self._record_operation(False, (time.time() - start_time) * 1000)
            return []

    async def close(self) -> None:
        """关闭连接"""
        # 注意: 不关闭共享驱动
        self._driver = None
        self._is_connected = False
        logger.debug("Neo4jGraphStore closed (shared driver preserved)")

    @classmethod
    async def close_shared(cls) -> None:
        """
        关闭共享驱动

        仅在应用关闭时调用
        """
        async with cls._shared_lock:
            if cls._shared_driver is not None:
                try:
                    await cls._shared_driver.close()
                    logger.info("Shared Neo4j driver closed")
                except Exception as e:
                    logger.error(f"Error closing shared Neo4j driver: {e}")
                finally:
                    cls._shared_driver = None
                    cls._shared_connected = False
