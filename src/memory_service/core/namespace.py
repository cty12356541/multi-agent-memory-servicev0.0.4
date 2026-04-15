"""
命名空间管理模块

提供：
- 命名空间生成和解析
- 多租户隔离
- 工作空间管理
"""

from dataclasses import dataclass
from typing import Optional, List
from enum import Enum


class NamespaceFormat(str, Enum):
    """命名空间格式"""
    STANDARD = "standard"  # tenant/workspace/agent
    WITH_TEAM = "with_team"  # tenant/workspace/team/agent
    WITH_SCOPE = "with_scope"  # tenant/workspace/space/scope_id/agent
    FULL = "full"  # 所有字段


@dataclass(frozen=True)
class Namespace:
    """
    命名空间值对象
    
    格式：tenant/workspace[/team[/scope_id]]/agent
    
    示例：
        - tenant1/ws1/agent1 (标准格式)
        - tenant1/ws1/team123/agent2 (带团队)
        - tenant1/ws1/private/agent3 (带作用域)
    """
    tenant_id: str
    workspace_id: str
    agent_name: str
    team_id: Optional[str] = None
    scope_id: Optional[str] = None
    
    def to_key(self, format: NamespaceFormat = NamespaceFormat.STANDARD) -> str:
        """
        转换为字符串 Key
        
        Args:
            format: 命名空间格式
        
        Returns:
            str: 命名空间 Key
        """
        parts = [self.tenant_id, self.workspace_id]
        
        if format == NamespaceFormat.WITH_TEAM and self.team_id:
            parts.append(self.team_id)
        elif format == NamespaceFormat.WITH_SCOPE and self.scope_id:
            parts.append(self.scope_id)
        elif format == NamespaceFormat.FULL:
            if self.team_id:
                parts.append(self.team_id)
            if self.scope_id:
                parts.append(self.scope_id)
        
        parts.append(self.agent_name)
        
        return "/".join(parts)
    
    def to_redis_prefix(self) -> str:
        """转换为 Redis 前缀"""
        return f"memory:{self.to_key()}"
    
    def to_postgres_schema(self) -> str:
        """转换为 PostgreSQL schema"""
        # 转换为合法的 schema 名称
        safe_tenant = self.tenant_id.replace("-", "_")
        safe_workspace = self.workspace_id.replace("-", "_")
        return f"tenant_{safe_tenant}_{safe_workspace}"
    
    def to_qdrant_collection(self) -> str:
        """转换为 Qdrant collection 名称"""
        return f"{self.tenant_id}_{self.workspace_id}_vectors"
    
    def to_neo4j_label(self) -> str:
        """转换为 Neo4j 节点标签"""
        return f"{self.tenant_id}{self.workspace_id}".replace("-", "")
    
    def with_agent(self, agent_name: str) -> "Namespace":
        """返回新 agent 的命名空间"""
        return Namespace(
            tenant_id=self.tenant_id,
            workspace_id=self.workspace_id,
            agent_name=agent_name,
            team_id=self.team_id,
            scope_id=self.scope_id,
        )
    
    def with_team(self, team_id: str) -> "Namespace":
        """返回新 team 的命名空间"""
        return Namespace(
            tenant_id=self.tenant_id,
            workspace_id=self.workspace_id,
            agent_name=self.agent_name,
            team_id=team_id,
            scope_id=self.scope_id,
        )
    
    @classmethod
    def from_key(cls, key: str) -> "Namespace":
        """
        从字符串 Key 解析命名空间
        
        Args:
            key: 命名空间 Key (格式：tenant/workspace/.../agent)
        
        Returns:
            Namespace: 命名空间对象
        """
        parts = key.split("/")
        
        if len(parts) < 3:
            raise ValueError(f"Invalid namespace key: {key}")
        
        tenant_id = parts[0]
        workspace_id = parts[1]
        agent_name = parts[-1]
        
        team_id = None
        scope_id = None
        
        if len(parts) == 4:
            # 可能是 team 或 scope
            if parts[2] not in ["private", "team", "global"]:
                team_id = parts[2]
            else:
                scope_id = parts[2]
        elif len(parts) == 5:
            team_id = parts[2]
            scope_id = parts[3]
        
        return cls(
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            agent_name=agent_name,
            team_id=team_id,
            scope_id=scope_id,
        )


class NamespaceBuilder:
    """
    命名空间构建器
    
    提供流畅的 API 构建命名空间
    """
    
    def __init__(
        self,
        tenant_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
    ):
        self._tenant_id = tenant_id
        self._workspace_id = workspace_id
        self._team_id = None
        self._scope_id = None
        self._agent_name = None
    
    def tenant(self, tenant_id: str) -> "NamespaceBuilder":
        """设置租户 ID"""
        self._tenant_id = tenant_id
        return self
    
    def workspace(self, workspace_id: str) -> "NamespaceBuilder":
        """设置工作空间 ID"""
        self._workspace_id = workspace_id
        return self
    
    def team(self, team_id: str) -> "NamespaceBuilder":
        """设置团队 ID"""
        self._team_id = team_id
        return self
    
    def scope(self, scope_id: str) -> "NamespaceBuilder":
        """设置作用域 ID"""
        self._scope_id = scope_id
        return self
    
    def agent(self, agent_name: str) -> "NamespaceBuilder":
        """设置代理名称"""
        self._agent_name = agent_name
        return self
    
    def build(self) -> Namespace:
        """构建命名空间"""
        if not all([self._tenant_id, self._workspace_id, self._agent_name]):
            raise ValueError("tenant_id, workspace_id, and agent_name are required")
        
        return Namespace(
            tenant_id=self._tenant_id,
            workspace_id=self._workspace_id,
            agent_name=self._agent_name,
            team_id=self._team_id,
            scope_id=self._scope_id,
        )


# 便捷函数
def create_namespace(
    tenant_id: str,
    workspace_id: str,
    agent_name: str,
    team_id: Optional[str] = None,
    scope_id: Optional[str] = None,
) -> Namespace:
    """创建命名空间"""
    return Namespace(
        tenant_id=tenant_id,
        workspace_id=workspace_id,
        agent_name=agent_name,
        team_id=team_id,
        scope_id=scope_id,
    )


def parse_namespace(key: str) -> Namespace:
    """解析命名空间"""
    return Namespace.from_key(key)
