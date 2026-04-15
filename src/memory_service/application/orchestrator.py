"""
改进的记忆服务编排器

实现优化的决策流程，更快更准的记忆操作

v0.0.3: 委托业务逻辑到领域层
- 请求分类 → domain.services.MemoryClassificationService
- 路由决策 → policies.PolicyEngine
- 指标收集 → metrics.MetricsCollector
- 事件发布 → domain.events.EventBus
"""

import logging
import time
import uuid
import re
from typing import List, Dict, Any, Optional
import asyncio

from memory_service.services.recall_service import ImprovedRecallService
from memory_service.services.router_service import RouterService
from memory_service.services.request_interpreter_v2 import RequestInterpreterV2
from memory_service.stores import (
    RedisShortTermStore,
    PostgresMidTermLogStore,
    QdrantVectorStore,
    PostgresFactStore,
    Neo4jGraphStore,
)
from memory_service.adapters import (
    BaseLLMAdapter,
    BaseEmbeddingAdapter,
    BaseRerankerAdapter,
)
from memory_service.domain.entities.memory import MemoryBlock
from memory_service.domain.entities.request_context import RequestContext
from memory_service.core.constants import MemoryType, RecallLayer, RequestType
from memory_service.core.exceptions import BackendUnavailableError

# 领域层委托
from memory_service.domain.services.memory_classification_service import MemoryClassificationService
from memory_service.policies.policy_engine import PolicyEngine
from memory_service.metrics import get_metrics_collector
from memory_service.domain.events.event_bus import get_event_bus
from memory_service.domain.events.system_events import (
    RequestReceivedEvent,
    RequestCompletedEvent,
    FastPathTriggeredEvent,
)


logger = logging.getLogger(__name__)


class ImprovedOrchestrator:
    """
    改进的编排器

    v0.0.3 优化的决策流程:

    1. 快速分类: 规则+轻量LLM判断请求类型
    2. 智能路由: 简单请求走极速通道(无LLM)
    3. 并行召回: 5层存储同时查询
    4. 增量更新: 写入时更新索引和缓存
    5. 异步晋升: 后台异步处理记忆晋升

    性能目标:
    - 极速通道: ≤100ms (50%请求)
    - 标准通道: ≤1500ms P95
    - 并发处理: 100 QPS
    """

    def __init__(
        self,
        recall_service: ImprovedRecallService,
        router_service: RouterService,
        request_interpreter: RequestInterpreterV2,
        redis_store: RedisShortTermStore,
        postgres_log_store: PostgresMidTermLogStore,
        qdrant_store: QdrantVectorStore,
        postgres_fact_store: PostgresFactStore,
        neo4j_store: Neo4jGraphStore,
        llm_adapter: BaseLLMAdapter,
        embedding_adapter: BaseEmbeddingAdapter,
        reranker_adapter: Optional[BaseRerankerAdapter] = None,
        config: Dict[str, Any] = None,
    ):
        self.recall_service = recall_service
        self.router_service = router_service
        self.request_interpreter = request_interpreter
        self.redis_store = redis_store
        self.postgres_log_store = postgres_log_store
        self.qdrant_store = qdrant_store
        self.postgres_fact_store = postgres_fact_store
        self.neo4j_store = neo4j_store
        self.llm_adapter = llm_adapter
        self.embedding_adapter = embedding_adapter
        self.reranker_adapter = reranker_adapter
        self.config = config or {}

        # 超时配置
        self.fast_path_timeout = self.config.get("fast_path_timeout", 0.1)  # 100ms
        self.standard_path_timeout = self.config.get("standard_path_timeout", 5.0)  # 5s

        # 领域层委托
        self._classifier = MemoryClassificationService()
        self._policy_engine = PolicyEngine(self.config)
        self._metrics = get_metrics_collector()
        self._event_bus = get_event_bus()

        logger.info("Initialized ImprovedOrchestrator with domain layer delegation")

    async def process_request(
        self,
        query: str,
        namespace: str,
        agent_id: str,
        request_type: Optional[RequestType] = None,
        context: Optional[RequestContext] = None,
    ) -> Dict[str, Any]:
        import time
        start_time = time.time()
        trace_id = f"trace_{uuid.uuid4().hex[:12]}"

        logger.info(f"[{trace_id}] Processing request: namespace={namespace}, agent_id={agent_id}")

        try:
            # 步骤1: 使用领域分类服务
            if request_type is None:
                request_type = self._classifier.classify_request(query)
                # 将字符串映射回枚举
                if isinstance(request_type, str):
                    try:
                        request_type = RequestType(request_type)
                    except ValueError:
                        request_type = RequestType.MIXED

            logger.debug(f"[{trace_id}] Request type: {request_type.value}")

            # 步骤2: 使用策略引擎做路由决策
            query_len = len(query)
            has_kw = bool(self._classifier._detect_query_intent(query) or self._classifier._detect_write_intent(query))
            route_decision = self._policy_engine.get_route_decision(
                query_length=query_len,
                has_keywords=has_kw,
                cache_available=True,
            )

            logger.debug(f"[{trace_id}] Route decision: {route_decision}")

            # 步骤3: 执行路由
            if route_decision == "fast":
                result = await self._execute_fast_path(query, namespace, agent_id, context)
                # 发布快速路径事件
                try:
                    self._event_bus.publish(FastPathTriggeredEvent(
                        request_id=trace_id,
                        query_preview=query[:100],
                        cache_hit=True,
                    ))
                except Exception:
                    pass
            else:
                result = await self._execute_standard_path(
                    query, namespace, agent_id, request_type, context
                )

            # 添加追踪信息
            result["trace_id"] = trace_id
            result["latency_ms"] = (time.time() - start_time) * 1000
            result["route"] = route_decision

            # 记录指标
            self._metrics.request_metrics.record_request(
                request_id=trace_id,
                request_type=request_type.value,
                route=route_decision,
                latency_ms=result["latency_ms"],
                success=result.get("success", True),
                namespace=namespace,
                agent_id=agent_id,
            )

            # 发布请求完成事件
            try:
                self._event_bus.publish(RequestCompletedEvent(
                    request_id=trace_id,
                    route=route_decision,
                    latency_ms=result["latency_ms"],
                    success=result.get("success", True),
                ))
            except Exception:
                pass

            logger.info(
                f"[{trace_id}] Request completed: "
                f"route={route_decision}, latency={result['latency_ms']:.2f}ms"
            )

            return result

        except Exception as e:
            safe_trace_id = locals().get("trace_id", f"trace_{uuid.uuid4().hex[:12]}")
            logger.error(f"[{safe_trace_id}] Request failed: {e}")
            # 记录失败指标
            self._metrics.request_metrics.record_request(
                request_id=safe_trace_id,
                request_type=request_type.value if request_type else "unknown",
                route="error",
                latency_ms=(time.time() - start_time) * 1000,
                success=False,
                error_type=type(e).__name__,
                namespace=namespace,
                agent_id=agent_id,
            )
            raise

    async def _classify_request_fast(
        self,
        query: str,
        namespace: str,
        agent_id: str,
    ) -> RequestType:
        """
        快速分类请求类型

        优化: 规则+缓存，避免频繁LLM调用
        """
        # 规则1: 检查关键词
        question_words = ["什么", "是什么", "如何", "怎么", "为什么", "which", "what", "how", "why"]
        is_question = any(word in query.lower() for word in question_words)

        write_words = ["记住", "保存", "记录", "添加", "remember", "save", "store", "add"]
        is_write = any(word in query.lower() for word in write_words)

        if is_write:
            return RequestType.WRITE
        elif is_question:
            return RequestType.QUERY
        else:
            # 规则不明确，使用缓存的解释器
            plan = await self.request_interpreter.interpret(query, namespace, agent_id)
            return plan.request_type

    async def _decide_route(
        self,
        query: str,
        request_type: RequestType,
        namespace: str,
        agent_id: str,
    ) -> str:
        """
        智能路由决策

        返回: "fast" | "standard"
        """
        # 路由规则
        if request_type == RequestType.WRITE:
            # 写入请求走标准通道
            return "standard"

        # 读取请求可能走极速通道
        if request_type == RequestType.QUERY:
            # 使用路由服务判断
            decision = await self.router_service.should_use_fast_path(query, namespace, agent_id)

            if decision:
                logger.debug(f"Routing to fast path: query='{query[:50]}...'")
                return "fast"
            else:
                return "standard"

        return "standard"

    async def _execute_fast_path(
        self,
        query: str,
        namespace: str,
        agent_id: str,
        context: Optional[RequestContext],
    ) -> Dict[str, Any]:
        """
        执行极速通道

        优化: 关键词+向量，无LLM，≤100ms
        """
        start_time = time.time()

        try:
            from memory_service.core.namespace import parse_namespace
            from memory_service.domain.entities.request_context import RequestContext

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
            route, payload = await self.router_service.route_request(query, ctx, top_k=20)

            if route == "fast" and payload:
                memories = payload
            else:
                memories = await self.recall_service.recall(
                    query=query,
                    namespace=namespace,
                    agent_id=agent_id,
                    layers=[
                        RecallLayer.SHORT_TERM,
                        RecallLayer.LONG_TERM_VECTOR,
                    ],
                    limit=5,
                )

            # 格式化结果
            content = self._format_fast_results(memories, query)

            latency_ms = (time.time() - start_time) * 1000

            return {
                "success": True,
                "content": content,
                "memories": self._to_api_memories(memories, namespace, agent_id),
                "memory_count": len(memories),
                "method": "fast_path",
                "latency_ms": latency_ms,
            }

        except Exception as e:
            logger.error(f"Fast path error: {e}")
            # 降级到标准通道
            logger.info("Falling back to standard path")
            return await self._execute_standard_path(query, namespace, agent_id, RequestType.QUERY, context)

    async def _execute_standard_path(
        self,
        query: str,
        namespace: str,
        agent_id: str,
        request_type: RequestType,
        context: Optional[RequestContext],
    ) -> Dict[str, Any]:
        """
        执行标准通道

        优化: 改进的LLM编排流程
        """
        start_time = time.time()

        try:
            if request_type == RequestType.QUERY:
                return await self._execute_read(query, namespace, agent_id, context)
            elif request_type == RequestType.WRITE:
                return await self._execute_write(query, namespace, agent_id, context)
            else:
                return await self._execute_complex(query, namespace, agent_id, context)

        except Exception as e:
            logger.error(f"Standard path error: {e}")
            raise BackendUnavailableError(f"Standard path execution failed: {e}")

    async def _execute_read(
        self,
        query: str,
        namespace: str,
        agent_id: str,
        context: Optional[RequestContext],
    ) -> Dict[str, Any]:
        """执行读取请求"""
        # 步骤1: 并行召回
        memories = await self.recall_service.recall(
            query=query,
            namespace=namespace,
            agent_id=agent_id,
            limit=20,
        )

        # 步骤2: 重排序(如果可用)
        if self.reranker_adapter and len(memories) > 1:
            documents = [{"id": str(i), "text": m.content} for i, m in enumerate(memories)]
            reranked = await self.reranker_adapter.rerank(query, documents, top_k=10)
            by_index = {str(i): m for i, m in enumerate(memories)}
            memories = [
                by_index[str(doc["id"])]
                for doc in reranked
                if str(doc.get("id", "")) in by_index
            ]

        # 步骤3: 格式化（简单事实查询默认不走LLM）
        if memories:
            if self._should_skip_llm_for_read(query, memories):
                content = self._format_read_without_llm(query, memories)
            else:
                # 保留 LLM 格式化作为复杂查询增强
                top_content = memories[0].content if memories else ""
                content = top_content if top_content else "\n".join([m.content for m in memories[:3]])
                context_text = "\n".join([f"- {m.content}" for m in memories[:5]])
                messages = [
                    {"role": "system", "content": "你是一个智能助手，根据记忆内容回答用户问题。"},
                    {"role": "user", "content": f"记忆:\n{context_text}\n\n问题: {query}"},
                ]
                try:
                    response = await self.llm_adapter.generate(messages, max_tokens=500)
                    if response and getattr(response, "content", None):
                        content = response.content
                except Exception as e:
                    logger.warning(f"LLM formatting failed, fallback to direct memory content: {e}")
        else:
            content = "抱歉，没有找到相关记忆。"

        return {
            "success": True,
            "content": content,
            "memories": self._to_api_memories(memories, namespace, agent_id),
            "memory_count": len(memories),
            "method": "standard_path_read",
        }

    async def _execute_write(
        self,
        query: str,
        namespace: str,
        agent_id: str,
        context: Optional[RequestContext],
    ) -> Dict[str, Any]:
        """执行写入请求"""
        # 轻量实现：先保证中期日志写入稳定可用，避免实体结构不一致导致失败
        from memory_service.stores.mid_term.postgres_log_store import MidTermLogEvent

        content = query.replace("记住:", "").replace("记住：", "").strip() or query
        event_id = f"evt_{uuid.uuid4().hex[:12]}"
        event = MidTermLogEvent(
            event_id=event_id,
            task_id=f"task_{uuid.uuid4().hex[:12]}",
            agent_id=agent_id,
            event_type="user_message",
            content=content,
            metadata={"namespace": namespace, "source": "user_input"},
        )
        await self.postgres_log_store.append(event)

        return {
            "success": True,
            "content": f"已保存: {content}",
            "block_id": event_id,
            "method": "standard_path_write",
        }

    async def _execute_complex(
        self,
        query: str,
        namespace: str,
        agent_id: str,
        context: Optional[RequestContext],
    ) -> Dict[str, Any]:
        """执行复杂请求"""
        # 使用LLM理解复杂请求
        messages = [
            {"role": "system", "content": "理解用户请求并执行相应操作。"},
            {"role": "user", "content": query},
        ]

        response = await self.llm_adapter.generate(messages, max_tokens=500)

        return {
            "success": True,
            "content": response.content,
            "method": "standard_path_complex",
        }

    async def _write_to_layers(self, memory: MemoryBlock) -> None:
        """并行写入多层存储"""
        tasks = []

        # 写入短期(Redis)
        tasks.append(self._write_short_term(memory))

        # 写入向量(Qdrant)
        tasks.append(self._write_vector(memory))

        # 并行执行
        await asyncio.gather(*tasks, return_exceptions=True)

    async def _write_short_term(self, memory: MemoryBlock) -> None:
        """写入短期存储"""
        try:
            key = f"{memory.namespace}:recent"
            await self.redis_store.set(key, memory, ttl_seconds=3600)
        except Exception as e:
            logger.error(f"Short-term write error: {e}")

    async def _write_vector(self, memory: MemoryBlock) -> None:
        """写入向量存储"""
        try:
            # 生成向量
            vector = await self.embedding_adapter.embed_text(memory.content)

            # 插入Qdrant
            await self.qdrant_store.insert(
                vector_id=memory.block_id,
                vector=vector,
                metadata={
                    "content": memory.content,
                    "namespace": memory.namespace,
                    "agent_id": memory.agent_id,
                },
            )
        except Exception as e:
            logger.error(f"Vector write error: {e}")

    async def _log_write_event(self, memory: MemoryBlock, agent_id: str, namespace: str) -> None:
        """记录写入事件"""
        try:
            from memory_service.stores.mid_term.postgres_log_store import MidTermLogEvent

            event = MidTermLogEvent(
                event_id=f"evt_{uuid.uuid4().hex[:12]}",
                task_id=memory.block_id,
                agent_id=agent_id,
                event_type="memory_write",
                content=memory.content,
                metadata={
                    "namespace": namespace,
                    "block_id": memory.block_id,
                },
            )

            await self.postgres_log_store.append(event)
        except Exception as e:
            logger.error(f"Log write error: {e}")

    def _format_fast_results(self, memories: List[MemoryBlock], query: str) -> str:
        """格式化极速通道结果"""
        if not memories:
            return "抱歉，没有找到相关记忆。"

        if len(memories) == 1:
            return memories[0].content

        # 多条记忆，简单拼接
        return "\n".join([f"- {m.content}" for m in memories[:3]])

    def _should_skip_llm_for_read(self, query: str, memories: List[MemoryBlock]) -> bool:
        """基于规则+特征分判断是否走无LLM格式化。"""
        decision = self._evaluate_simple_fact_query(query=query, memories=memories)
        logger.debug(
            "simple_fact_decision=%s score=%s features=%s",
            decision["is_simple_fact_query"],
            decision["score"],
            decision["features"],
        )
        return bool(decision["is_simple_fact_query"])

    def _evaluate_simple_fact_query(self, query: str, memories: List[MemoryBlock]) -> Dict[str, Any]:
        """简单事实问句判定（可解释特征）。"""
        q = (query or "").strip()
        features: Dict[str, Any] = {}
        score = 0

        # 特征1：长度（短句更像单属性查询）
        q_len = len(q)
        features["query_len"] = q_len
        if q_len <= 40:
            score += 2
        elif q_len <= 80:
            score += 1
        else:
            score -= 2

        # 特征2：疑问词命中（中英）
        wh_patterns = [
            r"什么",
            r"谁",
            r"哪里|哪儿|在哪",
            r"多少|几点|几岁",
            r"what|who|where|which|when|how many",
        ]
        wh_hits = sum(1 for p in wh_patterns if re.search(p, q, re.IGNORECASE))
        features["wh_hits"] = wh_hits
        score += min(2, wh_hits)

        # 特征3：单属性模式（权重最高）
        single_attr_patterns = [
            r"叫什么",
            r"在哪里|哪[里儿]",
            r"喜欢.*什么",
            r"用什么",
            r"手机号|电话|邮箱|生日|年龄",
            r"what\s+is",
            r"where\s+do",
            r"which\s+\w+",
        ]
        single_attr_hits = sum(1 for p in single_attr_patterns if re.search(p, q, re.IGNORECASE))
        features["single_attr_hits"] = single_attr_hits
        score += min(4, single_attr_hits * 2)

        # 特征4：复杂连接词（复杂问题降分）
        complex_markers = [
            r"并且|而且|同时|以及|然后",
            r"为什么|如何|怎么做|原理",
            r"对比|比较|优缺点|总结",
            r"\band\b|\bor\b|\bcompare\b|\bsummar",
        ]
        complex_hits = sum(1 for p in complex_markers if re.search(p, q, re.IGNORECASE))
        features["complex_hits"] = complex_hits
        score -= min(3, complex_hits)

        # 特征5：召回候选规模（候选太多往往不是单属性）
        mem_count = len(memories or [])
        features["memory_count"] = mem_count
        if mem_count <= 3:
            score += 1
        elif mem_count >= 8:
            score -= 1

        # 特征6：词性焦点数（单属性通常焦点词较少）
        focus_tokens = self._extract_query_focus(q)
        focus_count = len(focus_tokens)
        features["focus_count"] = focus_count
        if 1 <= focus_count <= 4:
            score += 1
        elif focus_count >= 7:
            score -= 1

        threshold = 4
        features["threshold"] = threshold
        return {
            "is_simple_fact_query": score >= threshold,
            "score": score,
            "features": features,
        }

    def _extract_query_focus(self, query: str) -> List[str]:
        """用 jieba 词性做轻量焦点词提取。"""
        try:
            import jieba.posseg as pseg

            focus_flags = {"n", "nr", "ns", "nt", "nz", "vn", "eng"}
            tokens: List[str] = []
            for w, flag in pseg.cut(query):
                ww = (w or "").strip()
                if len(ww) <= 1:
                    continue
                if flag in focus_flags:
                    tokens.append(ww.lower())
            return tokens[:6]
        except Exception:
            return []

    def _format_read_without_llm(self, query: str, memories: List[MemoryBlock]) -> str:
        """无LLM答案格式化：按查询焦点在召回结果中选Top1并直出。"""
        if not memories:
            return "抱歉，没有找到相关记忆。"

        focus = self._extract_query_focus(query)
        if not focus:
            return memories[0].content

        scored = []
        for m in memories:
            c = (m.content or "").lower()
            score = sum(1 for t in focus if t in c)
            scored.append((score, m.content))
        scored.sort(key=lambda x: x[0], reverse=True)

        best = scored[0][1] if scored else memories[0].content
        return best

    def _to_api_memories(self, memories: List[MemoryBlock], namespace: str, agent_id: str) -> List[Dict[str, Any]]:
        """将领域 MemoryBlock 转成 API schema 所需结构。"""
        type_map = {
            "short_term": "explicit",
            "mid_term_log": "implicit",
            "long_term_vector": "semantic",
            "long_term_relational": "procedural",
            "long_term_graph": "episodic",
            "explicit": "explicit",
            "implicit": "implicit",
            "semantic": "semantic",
            "procedural": "procedural",
            "episodic": "episodic",
        }
        out: List[Dict[str, Any]] = []
        for idx, m in enumerate(memories):
            meta = m.metadata or {}
            block_id = (
                meta.get("event_id")
                or meta.get("id")
                or m.title
                or f"mem_{idx}"
            )
            layer = str(meta.get("layer", RecallLayer.MID_TERM.value))
            mem_type_raw = getattr(m.memory_type, "value", str(m.memory_type))
            out.append(
                {
                    "block_id": str(block_id),
                    "content": m.content,
                    "namespace": m.namespace or namespace,
                    "agent_id": str(meta.get("agent_id", agent_id)),
                    "layer": layer,
                    "memory_type": type_map.get(mem_type_raw, "implicit"),
                    "metadata": meta,
                    "created_at": m.created_at,
                }
            )
        return out

    async def health_check(self) -> Dict[str, Any]:
        """健康检查"""
        health_status = {
            "recall_service": await self.recall_service.health_check(),
            "router_service": await self.router_service.health_check() if hasattr(self.router_service, 'health_check') else {},
            "stores": {},
        }

        # 检查存储
        for store_name, store in [
            ("redis", self.redis_store),
            ("postgres_log", self.postgres_log_store),
            ("qdrant", self.qdrant_store),
            ("postgres_fact", self.postgres_fact_store),
            ("neo4j", self.neo4j_store),
        ]:
            try:
                health = await store.health_check()
                health_status["stores"][store_name] = health.to_dict()
            except Exception as e:
                health_status["stores"][store_name] = {"healthy": False, "message": str(e)}

        return health_status
