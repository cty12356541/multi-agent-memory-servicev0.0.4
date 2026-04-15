"""
Neo4j 图存储

实现长期记忆的知识图谱存储
"""

import logging
import time
import uuid
import json
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
import asyncio

from memory_service.stores.base import BaseGraphStore, HealthCheckResult
from memory_service.core.exceptions import BackendUnavailableError


logger = logging.getLogger(__name__)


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
        if self._is_connected:
            return

        async with self._shared_lock:
            # 双重检查
            if self._is_connected:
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

                    logger.info(f"Connected to Neo4j at {self.uri}")

                self._driver = Neo4jGraphStore._shared_driver
                self._is_connected = True

            except Exception as e:
                logger.warning(f"Neo4j connection failed: {e}, using in-memory fallback")
                self._metrics.connection_errors += 1
                self._is_connected = False
                self._driver = None
                Neo4jGraphStore._shared_connected = False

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

            # 确保 node_id 存在
            if "node_id" not in properties:
                properties["node_id"] = f"node_{uuid.uuid4().hex[:12]}"

            node_id = properties["node_id"]

            if self._driver is not None:
                async with self._driver.session(database=self.database) as session:
                    # 构建 Cypher 创建语句
                    props_str = ", ".join([f"{k}: ${k}" for k in properties.keys()])
                    cypher = f"CREATE (n:{label} {{{props_str}}}) RETURN n.node_id as node_id"

                    result = await session.run(cypher, **properties)
                    record = await result.single()
                    node_id = record["node_id"] if record else node_id

                self._record_operation(True, (time.time() - start_time) * 1000)
                return node_id

            # 内存回退
            self._nodes[node_id] = {
                "labels": [label],
                "properties": properties,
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

            # 确保 rel_id 存在
            if "rel_id" not in properties:
                properties["rel_id"] = f"rel_{uuid.uuid4().hex[:12]}"

            if self._driver is not None:
                async with self._driver.session(database=self.database) as session:
                    # 构建 Cypher 创建语句
                    props_str = ", ".join([f"{k}: ${k}" for k in properties.keys()])
                    cypher = f"""
                        MATCH (from {{node_id: $from_node_id}})
                        MATCH (to {{node_id: $to_node_id}})
                        CREATE (from)-[r:{rel_type} {{{props_str}}}]->(to)
                        RETURN r.rel_id as rel_id
                    """

                    params = {
                        "from_node_id": from_node,
                        "to_node_id": to_node,
                        **properties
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
                    cypher = f"MATCH (n{label_part}) {where_clause} RETURN n LIMIT ${{limit}}"

                    params["limit"] = limit

                    result = await session.run(cypher, **params)
                    records = await result.data()

                    nodes = []
                    for record in records:
                        node = record["n"]
                        nodes.append({
                            "node_id": node.get("node_id"),
                            "labels": node.labels,
                            "properties": dict(node),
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
            logger.warning("Cannot execute Cypher with in-memory fallback")
            self._record_operation(False, (time.time() - start_time) * 1000)
            raise BackendUnavailableError("Cypher queries not supported with in-memory fallback")

        except Exception as e:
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
