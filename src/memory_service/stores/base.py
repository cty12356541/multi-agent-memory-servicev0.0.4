"""
存储层基础抽象

定义所有存储实现的接口和基础功能
"""

from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List, Generic, TypeVar
from dataclasses import dataclass
from datetime import datetime
import logging


logger = logging.getLogger(__name__)


T = TypeVar('T')


@dataclass
class HealthCheckResult:
    """健康检查结果"""
    healthy: bool
    latency_ms: float
    message: str
    details: Dict[str, Any] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "healthy": self.healthy,
            "latency_ms": self.latency_ms,
            "message": self.message,
            "details": self.details or {}
        }


@dataclass
class StoreMetrics:
    """存储指标"""
    operations_total: int = 0
    operations_success: int = 0
    operations_failed: int = 0
    avg_latency_ms: float = 0.0
    last_operation_time: Optional[datetime] = None
    connection_errors: int = 0
    timeout_errors: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "operations_total": self.operations_total,
            "operations_success": self.operations_success,
            "operations_failed": self.operations_failed,
            "avg_latency_ms": self.avg_latency_ms,
            "last_operation_time": self.last_operation_time.isoformat() if self.last_operation_time else None,
            "connection_errors": self.connection_errors,
            "timeout_errors": self.timeout_errors,
            "success_rate": self.operations_success / self.operations_total if self.operations_total > 0 else 0.0
        }


class BaseStore(ABC):
    """
    所有存储实现的基类

    提供通用的连接管理、健康检查、指标收集等功能
    """

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self._is_connected = False
        self._metrics = StoreMetrics()
        self._latencies: List[float] = []

    @abstractmethod
    async def _ensure_connection(self) -> None:
        """
        确保数据库连接已建立

        如果连接失败,应该记录错误但不抛出异常
        子类应该实现回退机制(如使用内存存储)
        """
        pass

    @abstractmethod
    async def health_check(self) -> HealthCheckResult:
        """
        执行健康检查

        Returns:
            HealthCheckResult: 健康检查结果,包含延迟信息
        """
        pass

    @abstractmethod
    async def close(self) -> None:
        """
        关闭连接并清理资源
        """
        pass

    def get_metrics(self) -> StoreMetrics:
        """
        获取存储指标

        Returns:
            StoreMetrics: 当前指标数据
        """
        return self._metrics

    def _record_operation(self, success: bool, latency_ms: float) -> None:
        """
        记录操作指标

        Args:
            success: 操作是否成功
            latency_ms: 操作延迟(毫秒)
        """
        self._metrics.operations_total += 1
        if success:
            self._metrics.operations_success += 1
        else:
            self._metrics.operations_failed += 1

        # 更新平均延迟(使用指数移动平均)
        if self._metrics.avg_latency_ms == 0:
            self._metrics.avg_latency_ms = latency_ms
        else:
            alpha = 0.1  # 平滑因子
            self._metrics.avg_latency_ms = alpha * latency_ms + (1 - alpha) * self._metrics.avg_latency_ms

        self._metrics.last_operation_time = datetime.now()

        # 保留最近 1000 次延迟用于百分位计算
        self._latencies.append(latency_ms)
        if len(self._latencies) > 1000:
            self._latencies.pop(0)

    def get_percentile_latency(self, percentile: float) -> float:
        """
        获取指定百分位的延迟

        Args:
            percentile: 百分位数 (0-100), 例如 50, 95, 99

        Returns:
            float: 该百分位的延迟值(毫秒)
        """
        if not self._latencies:
            return 0.0

        sorted_latencies = sorted(self._latencies)
        index = int(len(sorted_latencies) * percentile / 100)
        return sorted_latencies[min(index, len(sorted_latencies) - 1)]

    @property
    def is_connected(self) -> bool:
        """是否已连接"""
        return self._is_connected


class BaseVectorStore(BaseStore, ABC):
    """
    向量存储抽象

    用于存储和检索向量嵌入,支持语义搜索
    """

    @abstractmethod
    async def insert(
        self,
        vector_id: str,
        vector: List[float],
        metadata: Dict[str, Any]
    ) -> bool:
        """
        插入向量

        Args:
            vector_id: 向量唯一标识
            vector: 向量数据
            metadata: 元数据(如文本、命名空间等)

        Returns:
            bool: 是否成功
        """
        pass

    @abstractmethod
    async def search(
        self,
        query_vector: List[float],
        limit: int = 10,
        filters: Optional[Dict[str, Any]] = None,
        score_threshold: Optional[float] = None
    ) -> List[Dict[str, Any]]:
        """
        向量搜索

        Args:
            query_vector: 查询向量
            limit: 返回结果数量
            filters: 过滤条件(如命名空间、时间范围)
            score_threshold: 相似度阈值

        Returns:
            List[Dict]: 搜索结果,按相似度降序排列
            每个结果包含 id, score, metadata
        """
        pass

    @abstractmethod
    async def delete(self, vector_id: str) -> bool:
        """
        删除向量

        Args:
            vector_id: 向量 ID

        Returns:
            bool: 是否成功
        """
        pass

    @abstractmethod
    async def batch_insert(
        self,
        vectors: List[Dict[str, Any]]
    ) -> int:
        """
        批量插入向量

        Args:
            vectors: 向量列表,每个元素包含 id, vector, metadata

        Returns:
            int: 成功插入的数量
        """
        pass


class BaseRelationalStore(BaseStore, ABC):
    """
    关系存储抽象

    用于存储结构化数据和事实
    """

    @abstractmethod
    async def insert(self, table: str, data: Dict[str, Any]) -> str:
        """
        插入记录

        Args:
            table: 表名
            data: 记录数据

        Returns:
            str: 新记录的 ID
        """
        pass

    @abstractmethod
    async def query(
        self,
        table: str,
        filters: Dict[str, Any],
        limit: int = 100,
        offset: int = 0,
        order_by: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        查询记录

        Args:
            table: 表名
            filters: 过滤条件
            limit: 返回数量限制
            offset: 偏移量
            order_by: 排序字段

        Returns:
            List[Dict]: 查询结果
        """
        pass

    @abstractmethod
    async def get_by_id(self, table: str, record_id: str) -> Optional[Dict[str, Any]]:
        """
        根据 ID 获取记录

        Args:
            table: 表名
            record_id: 记录 ID

        Returns:
            Optional[Dict]: 记录数据,不存在则返回 None
        """
        pass

    @abstractmethod
    async def update(
        self,
        table: str,
        record_id: str,
        updates: Dict[str, Any]
    ) -> bool:
        """
        更新记录

        Args:
            table: 表名
            record_id: 记录 ID
            updates: 更新字段

        Returns:
            bool: 是否成功
        """
        pass

    @abstractmethod
    async def delete(self, table: str, record_id: str) -> bool:
        """
        删除记录

        Args:
            table: 表名
            record_id: 记录 ID

        Returns:
            bool: 是否成功
        """
        pass

    @abstractmethod
    async def execute_sql(
        self,
        sql: str,
        params: Optional[List[Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        执行原始 SQL 查询

        Args:
            sql: SQL 语句
            params: 参数

        Returns:
            List[Dict]: 查询结果
        """
        pass


class BaseGraphStore(BaseStore, ABC):
    """
    图存储抽象

    用于存储和查询知识图谱
    """

    @abstractmethod
    async def create_node(
        self,
        label: str,
        properties: Dict[str, Any]
    ) -> str:
        """
        创建节点

        Args:
            label: 节点标签(如 Entity, Concept)
            properties: 节点属性

        Returns:
            str: 节点 ID
        """
        pass

    @abstractmethod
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
            rel_type: 关系类型(如 RELATES_TO, CAUSES)
            properties: 关系属性

        Returns:
            bool: 是否成功
        """
        pass

    @abstractmethod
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
        pass

    @abstractmethod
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
        pass

    @abstractmethod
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
        pass

    @abstractmethod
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
            Optional[List[Dict]]: 路径节点列表,不存在则返回 None
        """
        pass

    @abstractmethod
    async def delete_node(self, node_id: str) -> bool:
        """
        删除节点

        Args:
            node_id: 节点 ID

        Returns:
            bool: 是否删除成功
        """
        pass

    @abstractmethod
    async def delete_relationships_by_source(self, mem_id: str, namespace: str) -> int:
        """
        删除指定来源记忆的所有关系

        Args:
            mem_id: 来源记忆 ID
            namespace: 命名空间

        Returns:
            int: 删除的关系数量
        """
        pass

    @abstractmethod
    async def update_node_properties(self, node_id: str, properties: Dict[str, Any]) -> bool:
        """
        更新节点属性

        Args:
            node_id: 节点 ID
            properties: 要更新的属性

        Returns:
            bool: 是否更新成功
        """
        pass
