"""
改进的请求解释器 - Request Interpreter v2

优化：
1. 更快的 fallback 计划生成
2. 更准确的意图识别
3. 支持极速通道判断
4. 减少 LLM 调用
"""

import logging
import re
from typing import Any, Optional, Tuple

from ..core.exceptions import LLMError
from ..core.constants import RequestType, RecallLayer, VisibilityScope
from ..domain.entities.plans import ExecutionPlan, RecallStep, WriteStep, PromoteStep
from ..domain.entities.request_context import RequestContext
from .router_service import RequestClassifier


logger = logging.getLogger(__name__)


class RequestInterpreterV2:
    """
    请求解释器 v2
    
    改进：
    1. 规则优先，LLM 兜底
    2. 快速分类器
    3. 缓存常见模式
    4. 降级策略
    """
    
    def __init__(self, llm_adapter: Any, config: Any):
        self.llm = llm_adapter
        self.config = config
        
        # 缓存
        self._plan_cache = {}
        self._cache_size = 100
        
        # 分类器
        self.classifier = RequestClassifier()
    
    async def interpret(
        self,
        request: str,
        ctx: RequestContext,
    ) -> ExecutionPlan:
        """
        解释请求，生成执行计划
        
        Args:
            request: 请求文本
            ctx: 请求上下文
        
        Returns:
            ExecutionPlan: 执行计划
        """
        # 1. 检查缓存
        cache_key = self._get_cache_key(request, ctx)
        if cache_key in self._plan_cache:
            logger.debug("Using cached plan")
            return self._plan_cache[cache_key]
        
        # 2. 快速分类
        request_type, confidence = self.classifier.classify_request(request)
        
        # 3. 高置信度直接生成规则计划
        if confidence >= 0.8:
            plan = self._generate_rule_plan(request, request_type, ctx)
        else:
            # 4. 低置信度使用 LLM
            try:
                plan = await self._generate_llm_plan(request, ctx)
            except Exception as e:
                logger.warning(f"LLM plan generation failed: {e}")
                plan = self._generate_fallback_plan(request, ctx)
        
        # 5. 缓存计划
        self._add_to_cache(cache_key, plan)
        
        return plan
    
    def _get_cache_key(self, request: str, ctx: RequestContext) -> str:
        """生成缓存键"""
        import hashlib
        content = f"{request}:{ctx.agent_name}:{ctx.workspace_id}"
        return hashlib.md5(content.encode()).hexdigest()
    
    def _add_to_cache(self, key: str, plan: ExecutionPlan) -> None:
        """添加到缓存"""
        if len(self._plan_cache) >= self._cache_size:
            # 移除最旧的缓存
            oldest_key = next(iter(self._plan_cache))
            del self._plan_cache[oldest_key]
        self._plan_cache[key] = plan
    
    def _generate_rule_plan(
        self,
        request: str,
        request_type: RequestType,
        ctx: RequestContext,
    ) -> ExecutionPlan:
        """生成规则计划"""
        
        # 根据请求类型生成默认计划
        recall_steps = [
            RecallStep(
                layers=[
                    RecallLayer.SHORT_TERM,
                    RecallLayer.MID_TERM,
                    RecallLayer.LONG_TERM_VECTOR,
                ],
                top_k=20,
                time_window_hours=24,
                filters={
                    "workspace_id": ctx.workspace_id,
                    "agent_name": ctx.agent_name,
                },
            ),
        ]
        
        # 如果包含关系查询
        if self._has_relation_query(request):
            recall_steps.append(
                RecallStep(
                    layers=[RecallLayer.LONG_TERM_GRAPH],
                    top_k=10,
                    filters={},
                )
            )
        
        return ExecutionPlan(
            request_type=request_type,
            reasoning="Rule-based plan generated",
            recall_steps=recall_steps,
            write_steps=[],
            promote_steps=[],
        )
    
    async def _generate_llm_plan(
        self,
        request: str,
        ctx: RequestContext,
    ) -> ExecutionPlan:
        """生成 LLM 计划"""
        
        prompt = self._build_prompt(request, ctx)
        
        try:
            response = await self.llm.generate(
                prompt=prompt,
                temperature=0.1,
                max_tokens=1000,
            )
            
            plan = self._parse_llm_response(response, ctx)
            return plan
            
        except Exception as e:
            logger.error(f"LLM plan generation failed: {e}")
            raise
    
    def _build_prompt(self, request: str, ctx: RequestContext) -> str:
        """构建 LLM 提示词"""
        return f"""You are a memory service planner. Generate an execution plan for the following request.

Request: {request}

Context:
- Agent: {ctx.agent_name}
- Workspace: {ctx.workspace_id}
- Can Read: {ctx.can_read}
- Can Write: {ctx.can_write}

Available Memory Layers:
- SHORT_TERM: Recent working memory (TTL: 3600s)
- MID_TERM: Behavioral logs (importance >= 0.65)
- LONG_TERM_VECTOR: Semantic search (Qdrant)
- LONG_TERM_RELATIONAL: Structured facts (PostgreSQL)
- LONG_TERM_GRAPH: Knowledge graph (Neo4j)

Generate a JSON plan with this structure:
{{
  "request_type": "query",
  "reasoning": "Brief explanation",
  "recall_steps": [
    {{
      "layers": ["LONG_TERM_VECTOR", "MID_TERM"],
      "top_k": 20,
      "time_window_hours": 24,
      "filters": {{}}
    }}
  ],
  "write_steps": [],
  "promote_steps": []
}}

Rules:
- If the user asks for recent decisions or summaries, include MID_TERM and LONG_TERM_VECTOR
- If the user asks for relationships or dependencies, include LONG_TERM_GRAPH
- If the user asks to save or remember, include write_steps
- Keep reasoning concise (1-2 sentences)

Output ONLY the JSON, no other text."""
    
    def _parse_llm_response(self, response: str, ctx: RequestContext) -> ExecutionPlan:
        """解析 LLM 响应"""
        import json
        
        try:
            # 提取 JSON
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if not json_match:
                raise ValueError("No JSON found in LLM response")
            
            plan_data = json.loads(json_match.group())
            return ExecutionPlan.from_dict(plan_data)
            
        except Exception as e:
            logger.error(f"Failed to parse LLM response: {e}")
            raise
    
    def _generate_fallback_plan(
        self,
        request: str,
        ctx: RequestContext,
    ) -> ExecutionPlan:
        """生成降级计划"""
        return ExecutionPlan(
            request_type=RequestType.QUERY,
            reasoning="Fallback plan due to LLM failure",
            recall_steps=[
                RecallStep(
                    layers=[
                        RecallLayer.SHORT_TERM,
                        RecallLayer.MID_TERM,
                        RecallLayer.LONG_TERM_VECTOR,
                    ],
                    top_k=20,
                    time_window_hours=24,
                    filters={},
                ),
            ],
            write_steps=[],
            promote_steps=[],
        )
    
    def _has_relation_query(self, request: str) -> bool:
        """判断是否包含关系查询"""
        relation_patterns = [
            r'(依赖|关联|相关|belong|report|manager)',
            r'(关系|图谱|graph|relation)',
        ]
        
        request_lower = request.lower()
        return any(re.search(pattern, request_lower) for pattern in relation_patterns)
