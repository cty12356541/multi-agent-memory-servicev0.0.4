"""
领域实体 - 请求上下文

定义：
- RequestContext: 请求上下文
- AgentInfo: 代理信息
- WorkspaceInfo: 工作空间信息
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set
from datetime import datetime

from memory_service.core.constants import TokenPermission, ResponseMode, AuthType
from memory_service.core.namespace import Namespace


@dataclass
class AgentInfo:
    """代理信息"""
    agent_name: str
    agent_id: Optional[str] = None
    agent_type: str = "default"  # llm, rule_based, hybrid
    capabilities: Set[str] = field(default_factory=set)
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    @property
    def can_llm(self) -> bool:
        """是否可以调用 LLM"""
        return "llm" in self.capabilities or self.agent_type == "llm"
    
    @property
    def can_search(self) -> bool:
        """是否可以搜索"""
        return "search" in self.capabilities


@dataclass
class WorkspaceInfo:
    """工作空间信息"""
    workspace_id: str
    tenant_id: str
    workspace_name: str = ""
    team_id: Optional[str] = None
    settings: Dict[str, Any] = field(default_factory=dict)
    
    def to_namespace(self, agent_name: str) -> Namespace:
        """转换为命名空间"""
        return Namespace(
            tenant_id=self.tenant_id,
            workspace_id=self.workspace_id,
            agent_name=agent_name,
            team_id=self.team_id,
        )


@dataclass
class RequestContext:
    """
    请求上下文
    
    包含：
    - 用户认证信息
    - 租户和工作空间信息
    - 代理信息
    - 请求控制参数
    """
    # 基础信息
    request_id: str
    agent_name: str
    workspace_id: str
    tenant_id: str = "default"
    
    # 认证信息
    user_id: Optional[str] = None
    username: Optional[str] = None
    email: Optional[str] = None
    roles: Set[str] = field(default_factory=set)
    token_permission: TokenPermission = TokenPermission.READ
    auth_type: AuthType = AuthType.TOKEN_KEY
    scopes: Set[str] = field(default_factory=set)
    
    # 会话信息
    team_id: Optional[str] = None
    session_id: Optional[str] = None
    task_id: Optional[str] = None
    
    # 请求控制
    dry_run: bool = False
    write_back: bool = True
    response_mode: ResponseMode = ResponseMode.AGENT_FRIENDLY
    
    # 性能控制
    timeout_seconds: Optional[float] = None
    max_tokens: Optional[int] = None
    
    # 元数据
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    @property
    def can_read(self) -> bool:
        """是否有读权限"""
        return self.token_permission in [
            TokenPermission.READ,
            TokenPermission.RW,
            TokenPermission.ADMIN,
        ]
    
    @property
    def can_write(self) -> bool:
        """是否有写权限"""
        return self.token_permission in [
            TokenPermission.WRITE,
            TokenPermission.RW,
            TokenPermission.ADMIN,
        ]
    
    @property
    def is_admin(self) -> bool:
        """是否是管理员"""
        return self.token_permission == TokenPermission.ADMIN or "admin" in self.roles
    
    def to_namespace(self) -> Namespace:
        """转换为命名空间"""
        return Namespace(
            tenant_id=self.tenant_id,
            workspace_id=self.workspace_id,
            agent_name=self.agent_name,
            team_id=self.team_id,
        )
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "request_id": self.request_id,
            "agent_name": self.agent_name,
            "workspace_id": self.workspace_id,
            "tenant_id": self.tenant_id,
            "user_id": self.user_id,
            "username": self.username,
            "email": self.email,
            "roles": list(self.roles),
            "token_permission": self.token_permission.value,
            "auth_type": self.auth_type.value,
            "scopes": list(self.scopes),
            "team_id": self.team_id,
            "session_id": self.session_id,
            "task_id": self.task_id,
            "dry_run": self.dry_run,
            "write_back": self.write_back,
            "response_mode": self.response_mode.value,
            "timeout_seconds": self.timeout_seconds,
            "max_tokens": self.max_tokens,
            "metadata": self.metadata,
        }
    
    @classmethod
    def create(
        cls,
        tenant_id: str,
        workspace_id: str,
        agent_name: str,
        token_permission: TokenPermission = TokenPermission.READ,
        user_id: Optional[str] = None,
        username: Optional[str] = None,
        roles: Optional[Set[str]] = None,
        auth_type: AuthType = AuthType.TOKEN_KEY,
        team_id: Optional[str] = None,
        session_id: Optional[str] = None,
        task_id: Optional[str] = None,
        request_id: Optional[str] = None,
        dry_run: bool = False,
        write_back: bool = True,
        response_mode: ResponseMode = ResponseMode.AGENT_FRIENDLY,
        **kwargs,
    ) -> "RequestContext":
        """
        创建请求上下文
        
        Args:
            tenant_id: 租户 ID
            workspace_id: 工作空间 ID
            agent_name: 代理名称
            token_permission: Token 权限
            user_id: 用户 ID
            username: 用户名
            roles: 角色集合
            auth_type: 认证类型
            team_id: 团队 ID
            session_id: 会话 ID
            task_id: 任务 ID
            request_id: 请求 ID
            dry_run: 是否为演练模式
            write_back: 是否写回
            response_mode: 响应模式
            **kwargs: 其他元数据
        
        Returns:
            RequestContext: 请求上下文对象
        """
        import uuid
        
        return cls(
            request_id=request_id or str(uuid.uuid4()),
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            agent_name=agent_name,
            user_id=user_id,
            username=username,
            roles=roles or set(),
            token_permission=token_permission,
            auth_type=auth_type,
            team_id=team_id,
            session_id=session_id,
            task_id=task_id,
            dry_run=dry_run,
            write_back=write_back,
            response_mode=response_mode,
            metadata=kwargs,
        )
    
    def with_agent(self, agent_name: str) -> "RequestContext":
        """返回新 agent 的上下文"""
        return RequestContext(
            request_id=self.request_id,
            agent_name=agent_name,
            workspace_id=self.workspace_id,
            tenant_id=self.tenant_id,
            user_id=self.user_id,
            username=self.username,
            email=self.email,
            roles=self.roles.copy(),
            token_permission=self.token_permission,
            auth_type=self.auth_type,
            scopes=self.scopes.copy(),
            team_id=self.team_id,
            session_id=self.session_id,
            task_id=self.task_id,
            dry_run=self.dry_run,
            write_back=self.write_back,
            response_mode=self.response_mode,
            timeout_seconds=self.timeout_seconds,
            max_tokens=self.max_tokens,
            metadata=self.metadata.copy(),
        )
    
    def as_dry_run(self) -> "RequestContext":
        """返回演练模式的上下文"""
        return RequestContext(
            request_id=self.request_id,
            agent_name=self.agent_name,
            workspace_id=self.workspace_id,
            tenant_id=self.tenant_id,
            user_id=self.user_id,
            username=self.username,
            email=self.email,
            roles=self.roles.copy(),
            token_permission=self.token_permission,
            auth_type=self.auth_type,
            scopes=self.scopes.copy(),
            team_id=self.team_id,
            session_id=self.session_id,
            task_id=self.task_id,
            dry_run=True,
            write_back=False,
            response_mode=self.response_mode,
            timeout_seconds=self.timeout_seconds,
            max_tokens=self.max_tokens,
            metadata=self.metadata.copy(),
        )
