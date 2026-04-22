"""
智能路由服务 - Router Service

决策：走极速通道还是标准通道
目标：最大化极速通道覆盖率，保证准确率
"""

import logging
import re
from typing import Any, Optional, Tuple

from .fast_recall_service import FastRecallService
from ..core.constants import RequestType
from ..core.namespace import parse_namespace
from ..domain.entities.request_context import RequestContext
from ..utils.keyword_tokenize import extract_keywords as tokenize_keywords


logger = logging.getLogger(__name__)


class RouterService:
    """
    智能路由服务
    
    决策流程：
    1. 快速判断（规则 + 统计）
    2. 尝试极速通道
    3. 验证极速通道质量
    4. 降级到标准通道
    """
    
    def __init__(
        self,
        fast_recall_service: FastRecallService,
        config: Any,
    ):
        self.fast_recall = fast_recall_service
        self.config = config
        
        # 路由统计
        self._stats = {
            "total_requests": 0,
            "fast_path_attempts": 0,
            "fast_path_success": 0,
            "fast_path_fallback": 0,
            "standard_path": 0,
        }

    def _context_for_route(self, namespace: str, agent_id: str) -> RequestContext:
        ns = parse_namespace(namespace)
        agent_name = agent_id or ns.agent_name
        ctx = RequestContext.create(
            ns.tenant_id,
            ns.workspace_id,
            agent_name=agent_name,
            team_id=ns.team_id,
        )
        if agent_id:
            ctx.metadata["agent_id"] = agent_id
        return ctx

    async def should_use_fast_path(
        self,
        query: str,
        namespace: str,
        agent_id: str,
    ) -> bool:
        """编排器用：是否可走极速通道（含一次完整极速召回与质量校验）。"""
        try:
            ctx = self._context_for_route(namespace, agent_id)
        except ValueError:
            return False
        route, payload = await self.route_request(query, ctx, top_k=20)
        return route == "fast" and payload is not None

    async def route_request(
        self,
        query: str,
        ctx: Any,
        top_k: int = 20,
    ) -> Tuple[str, Any]:
        """
        路由请求到极速通道或标准通道
        
        Args:
            query: 查询文本
            ctx: 请求上下文
            top_k: 返回数量
        
        Returns:
            Tuple[str, Any]: (通道类型, 结果)
        """
        self._stats["total_requests"] += 1
        
        # 1. 判断是否适合极速通道
        is_candidate = await self.fast_recall.is_fast_path_candidate(query, ctx)
        
        if not is_candidate:
            logger.debug("Request not suitable for fast path")
            self._stats["standard_path"] += 1
            return "standard", None
        
        # 2. 尝试极速通道
        self._stats["fast_path_attempts"] += 1
        
        try:
            fast_results = await self.fast_recall.fast_recall(query, ctx, top_k)
            
            # 3. 验证极速通道质量
            if self._validate_fast_path_quality(query, fast_results):
                self._stats["fast_path_success"] += 1
                logger.info("Fast path succeeded", extra={"query_length": len(query)})
                return "fast", fast_results
            else:
                # 质量不达标，降级到标准通道
                logger.info("Fast path quality insufficient, fallback to standard")
                self._stats["fast_path_fallback"] += 1
                return "standard", None
                
        except Exception as e:
            logger.warning(f"Fast path failed: {e}")
            self._stats["fast_path_fallback"] += 1
            return "standard", None
    
    def _validate_fast_path_quality(
        self,
        query: str,
        results: list,
    ) -> bool:
        """
        验证极速通道质量
        
        Args:
            query: 查询文本
            results: 极速通道结果
        
        Returns:
            bool: 质量是否达标
        """
        # 条件 1: 有结果
        if not results or len(results) < 1:
            return False
        
        # 条件 2: 置信度
        avg_confidence = sum(r.confidence for r in results) / len(results)
        if avg_confidence < 0.5:
            return False
        
        # 条件 3: 结果相关性（简单检查）
        # 检查结果中是否包含查询关键词
        query_keywords = set(self._extract_keywords(query))
        has_relevant_result = False
        
        for result in results[:5]:
            result_keywords = set(self._extract_keywords(result.content))
            # 至少有一个关键词匹配
            if query_keywords & result_keywords:
                has_relevant_result = True
                break
        
        if not has_relevant_result:
            return False
        
        return True
    
    def _extract_keywords(self, text: str) -> list:
        """提取关键词（与 FastRecall 倒排一致）"""
        return tokenize_keywords(text)
    
    def get_stats(self) -> dict:
        """获取路由统计"""
        total = self._stats["total_requests"]
        if total == 0:
            return self._stats
        
        return {
            **self._stats,
            "fast_path_rate": self._stats["fast_path_attempts"] / total if total > 0 else 0,
            "fast_path_success_rate": self._stats["fast_path_success"] / self._stats["fast_path_attempts"] if self._stats["fast_path_attempts"] > 0 else 0,
        }


class RequestClassifier:
    """
    请求分类器
    
    分类请求类型，帮助路由决策
    """
    
    # 简单查询模式
    SIMPLE_PATTERNS = [
        # 事实查询
        r'(是什么|是多少|哪些|what|who|how many)',
        # 状态查询
        r'(状态|status|当前|current)',
        # ID 查询
        r'[a-z0-9_]{8,}',  # ID 格式
        # 列表查询
        r'(列表|所有|list|all)',
    ]
    
    # 复杂查询模式
    COMPLEX_PATTERNS = [
        # 推理查询
        r'(为什么|why|如何|how to|怎样)',
        # 比较查询
        r'(区别|差异|比较|vs|versus)',
        # 聚合查询
        r'(总计|平均|最大|最小|sum|average|max|min)',
        # 多跳推理
        r'(依赖|关联|相关|related)',
        # 时间范围
        r'(最近|过去|未来|last|past|future).*\d+\s*(天|小时|day|hour)',
    ]
    
    @classmethod
    def classify_request(
        cls,
        query: str,
    ) -> Tuple[RequestType, float]:
        """
        分类请求
        
        Args:
            query: 查询文本
        
        Returns:
            Tuple[RequestType, float]: (请求类型, 置信度)
        """
        query_lower = query.lower()
        
        # 检查简单模式
        for pattern in cls.SIMPLE_PATTERNS:
            if re.search(pattern, query_lower):
                return RequestType.QUERY, 0.9
        
        # 检查复杂模式
        for pattern in cls.COMPLEX_PATTERNS:
            if re.search(pattern, query_lower):
                return RequestType.QUERY, 0.7
        
        # 默认为查询
        return RequestType.QUERY, 0.5
    
    @classmethod
    def estimate_complexity(
        cls,
        query: str,
    ) -> float:
        """
        估计查询复杂度
        
        Args:
            query: 查询文本
        
        Returns:
            float: 复杂度 (0-1, 越高越复杂)
        """
        complexity = 0.0
        
        # 长度因子
        complexity += min(len(query) / 100, 0.3)
        
        # 子句数量（逗号、句号）
        complexity += min(query.count(',') + query.count('。'), 0.2)
        
        # 疑问词数量
        question_words = len(re.findall(r'(什么|如何|为什么|which|who|what|how)', query, re.IGNORECASE))
        complexity += min(question_words * 0.1, 0.2)
        
        # 逻辑连接词
        logical_words = len(re.findall(r'(并且|或者|但是|然而|不仅|而且|and|or|but|however)', query, re.IGNORECASE))
        complexity += min(logical_words * 0.1, 0.2)
        
        return min(complexity, 1.0)
