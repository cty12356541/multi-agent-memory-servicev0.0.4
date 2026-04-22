"""
极速召回服务 - Fast Recall Service

目标：简单问题 ≤ 100ms 响应，不走 LLM
策略：关键词匹配 + 向量检索 + 轻量重排
"""

import asyncio
import hashlib
import logging
import re
from dataclasses import asdict, is_dataclass
from typing import List, Dict, Any, Optional, Set
from datetime import datetime

from ..core.exceptions import FastPathError
from ..core.constants import MemoryType
from ..domain.entities.memory import MemoryBlock
from ..domain.entities.request_context import RequestContext
from ..utils.keyword_tokenize import extract_keywords as tokenize_keywords


logger = logging.getLogger(__name__)


def _orchestration_dict(config: Any) -> Dict[str, Any]:
    o = getattr(config, "orchestration", None)
    if o is None:
        return {}
    if isinstance(o, dict):
        return o
    if is_dataclass(o):
        return asdict(o)
    return {}


class FastRecallService:
    """
    极速召回服务
    
    核心优化：
    1. 关键词倒排索引（Redis）
    2. 预计算向量缓存（Redis）
    3. 并行检索（关键词 + 向量）
    4. 本地轻量重排（BGE-Reranker）
    5. 结果缓存（5 分钟 TTL）
    """
    
    def __init__(
        self,
        redis_store: Any,
        qdrant_store: Any,
        reranker_adapter: Any,
        embedding_adapter: Any,
        config: Any,
    ):
        self.redis_store = redis_store
        self.qdrant_store = qdrant_store
        self.reranker = reranker_adapter
        self.embedding = embedding_adapter
        self.config = config

        orch = _orchestration_dict(config)
        # 缓存配置
        self.cache_ttl = int(orch.get("fast_path_cache_ttl_seconds", 300))
        self.max_length = int(orch.get("fast_path_max_query_length", 200))
        self.min_confidence = float(orch.get("fast_path_min_confidence", 0.5))
        self.vector_score_threshold = float(orch.get("vector_score_threshold", 0.45))
        
        # 关键词倒排索引
        self._inverted_index_enabled = True
    
    async def is_fast_path_candidate(
        self,
        query: str,
        ctx: RequestContext,
    ) -> bool:
        """
        判断是否适合极速通道
        
        Args:
            query: 查询文本
            ctx: 请求上下文
        
        Returns:
            bool: 是否可以走极速通道
        """
        # 条件 1: 问题长度
        if len(query) > self.max_length:
            return False
        
        # 条件 2: 检查缓存
        query_hash = self._hash_query(query)
        cache_key = f"fast_recall:{ctx.to_namespace().to_key()}:{query_hash}"
        if await self.redis_store.exists(cache_key):
            return True
        
        # 条件 3: 关键词匹配（意图明确）
        if self._is_factual_query(query):
            return True
        
        # 条件 4: 热点问题
        if await self._is_hot_question(query, ctx):
            return True
        
        return False
    
    async def fast_recall(
        self,
        query: str,
        ctx: RequestContext,
        top_k: int = 20,
    ) -> List[MemoryBlock]:
        """
        极速召回
        
        Args:
            query: 查询文本
            ctx: 请求上下文
            top_k: 返回数量
        
        Returns:
            List[MemoryBlock]: 记忆块列表
        
        Raises:
            FastPathError: 极速通道失败
        """
        start_time = datetime.utcnow()
        
        try:
            # 1. 检查缓存
            query_hash = self._hash_query(query)
            cache_key = f"fast_recall:{ctx.to_namespace().to_key()}:{query_hash}"
            
            cached = await self.redis_store.get(cache_key)
            if cached:
                return self._deserialize_results(cached)
            
            # 2. 并行检索
            keyword_results, vector_results = await asyncio.gather(
                self._keyword_match(query, ctx, top_k=10),
                self._vector_search(query, ctx, top_k=10),
                return_exceptions=True,
            )
            
            # 3. 合并去重
            merged = self._merge_and_deduplicate(
                keyword_results if not isinstance(keyword_results, Exception) else [],
                vector_results if not isinstance(vector_results, Exception) else [],
            )
            
            if not merged:
                # 如果极速通道没有结果，标记失败（不抛异常，让标准通道处理）
                raise FastPathError("No results from fast path")
            
            # 4. 轻量重排
            reranked = await self._lightweight_rerank(query, merged, top_k)
            
            # 5. 缓存结果
            serialized = self._serialize_results(reranked)
            await self.redis_store.setex(
                cache_key,
                self.cache_ttl,
                serialized,
            )
            
            duration = (datetime.utcnow() - start_time).total_seconds() * 1000
            logger.info(
                f"Fast recall completed in {duration:.0f}ms",
                extra={
                    "query_length": len(query),
                    "results": len(reranked),
                    "duration_ms": duration,
                },
            )
            
            return reranked
            
        except FastPathError:
            raise
        except Exception as e:
            logger.error(f"Fast path failed: {e}")
            raise FastPathError(f"Fast recall failed: {str(e)}")
    
    async def _keyword_match(
        self,
        query: str,
        ctx: RequestContext,
        top_k: int = 10,
    ) -> List[MemoryBlock]:
        """关键词匹配"""
        if not self._inverted_index_enabled:
            return []
        
        # 分词
        keywords = self._extract_keywords(query)
        if not keywords:
            return []
        
        # 查询倒排索引
        namespace = ctx.to_namespace().to_redis_prefix()
        
        # 对每个关键词查询
        all_results = []
        for keyword in keywords[:3]:  # 只用前 3 个关键词
            key = f"inverted:{namespace}:{keyword}"
            results = await self.redis_store.zrevrange(
                key,
                0,
                top_k - 1,
                withscores=True,
            )
            
            for item, score in results:
                try:
                    block_data = await self.redis_store.hgetall(f"memory:{namespace}:{item}")
                    if block_data:
                        all_results.append(self._parse_redis_block(block_data, score))
                except Exception as e:
                    logger.warning(f"Failed to parse block {item}: {e}")
        
        return all_results[:top_k]
    
    async def _vector_search(
        self,
        query: str,
        ctx: RequestContext,
        top_k: int = 10,
    ) -> List[MemoryBlock]:
        """向量检索"""
        # 生成向量
        try:
            query_vector = await self.embedding.embed_text(query)
        except Exception as e:
            logger.error(f"Embedding failed: {e}")
            return []

        agent_id = (ctx.metadata or {}).get("agent_id") or ctx.agent_name

        # Qdrant 搜索
        try:
            search_result = await self.qdrant_store.search(
                query_vector=query_vector,
                limit=top_k,
                filters={
                    "namespace": ctx.to_namespace().to_key(),
                    "agent_id": agent_id,
                },
                score_threshold=self.vector_score_threshold,
            )
            
            blocks = []
            for hit in search_result:
                block = MemoryBlock(
                    rank=0,
                    memory_type=MemoryType.LONG_TERM_VECTOR,
                    title=hit.payload.get("title", ""),
                    content=hit.payload.get("original_text", "") or hit.payload.get("text", "") or hit.payload.get("content", ""),
                    reason=f"Vector similarity: {hit.score:.3f}",
                    source_refs=[f"vector:{hit.id}"],
                    confidence=float(hit.score),
                    created_at=hit.payload.get("created_at"),
                    namespace=ctx.to_namespace().to_key(),
                    metadata=hit.payload,
                )
                blocks.append(block)
            
            return blocks
            
        except Exception as e:
            logger.error(f"Vector search failed: {e}")
            return []
    
    def _merge_and_deduplicate(
        self,
        keyword_results: List[MemoryBlock],
        vector_results: List[MemoryBlock],
    ) -> List[MemoryBlock]:
        """合并并去重结果"""
        seen = set()
        merged = []
        
        # 关键词结果优先（通常更精确）
        for block in keyword_results:
            # 使用内容哈希去重
            content_hash = hashlib.md5(block.content.encode()).hexdigest()
            if content_hash not in seen:
                seen.add(content_hash)
                merged.append(block)
        
        # 向量结果补充
        for block in vector_results:
            content_hash = hashlib.md5(block.content.encode()).hexdigest()
            if content_hash not in seen:
                seen.add(content_hash)
                merged.append(block)
        
        return merged
    
    async def _lightweight_rerank(
        self,
        query: str,
        blocks: List[MemoryBlock],
        top_k: int = 20,
    ) -> List[MemoryBlock]:
        """轻量重排"""
        if not blocks:
            return blocks
        if self.reranker is None or len(blocks) <= top_k:
            return blocks[:top_k]

        try:
            documents = [{"id": str(i), "text": b.content} for i, b in enumerate(blocks)]
            reranked = await self.reranker.rerank(
                query=query,
                documents=documents,
                top_k=top_k,
            )

            by_index = {str(i): b for i, b in enumerate(blocks)}
            reranked_blocks: List[MemoryBlock] = []
            for doc in reranked:
                idx = str(doc.get("id", ""))
                if idx in by_index:
                    block = by_index[idx]
                    block.rank = len(reranked_blocks) + 1
                    reranked_blocks.append(block)

            return reranked_blocks if reranked_blocks else blocks[:top_k]

        except Exception as e:
            logger.warning(f"Rerank failed, returning original order: {e}")
            return blocks[:top_k]
    
    def _extract_keywords(self, text: str) -> List[str]:
        """提取关键词（jieba + 英文词，与倒排索引写入一致）"""
        return tokenize_keywords(text)
    
    def _is_factual_query(self, query: str) -> bool:
        """判断是否为事实查询"""
        # 事实查询特征：
        # 1. 包含 "是什么"、"是多少"、"哪些" 等
        # 2. 包含具体实体（大写字母、数字等）
        # 3. 较短
        
        factual_patterns = [
            r'是什么|是多少|哪些|who|what|how many',
            r'[A-Z][a-z]+[A-Z]',  # 驼峰命名（可能是实体）
            r'\d{4,}',  # 数字（可能是 ID）
            r'[a-z]+_[a-z]+',  # 下划线命名（可能是变量名）
        ]
        
        query_lower = query.lower()
        for pattern in factual_patterns:
            if re.search(pattern, query_lower, re.IGNORECASE):
                return True
        
        return False
    
    async def _is_hot_question(
        self,
        query: str,
        ctx: RequestContext,
    ) -> bool:
        """判断是否为热点问题"""
        # 检查查询频率
        key = f"question_freq:{ctx.to_namespace().to_key()}:{self._hash_query(query)}"
        
        try:
            freq = await self.redis_store.incr(key)
            await self.redis_store.expire(key, 3600)  # 1 小时过期
            return freq >= 10  # 1 小时内查询 10 次以上
        except Exception:
            return False
    
    def _hash_query(self, query: str) -> str:
        """哈希查询字符串"""
        return hashlib.md5(query.encode()).hexdigest()
    
    def _serialize_results(self, blocks: List[MemoryBlock]) -> str:
        """序列化结果"""
        import json
        return json.dumps([b.to_dict() for b in blocks])
    
    def _deserialize_results(self, data: str) -> List[MemoryBlock]:
        """反序列化结果"""
        import json
        from ..domain.entities.memory import create_memory_block
        
        blocks_data = json.loads(data)
        blocks = []
        for block_data in blocks_data:
            block = MemoryBlock(
                rank=block_data.get("rank", 0),
                memory_type=MemoryType(block_data.get("memory_type", "long_term_vector")),
                title=block_data.get("title", ""),
                content=block_data.get("content", ""),
                reason=block_data.get("reason", ""),
                source_refs=block_data.get("source_refs", []),
                confidence=block_data.get("confidence", 0.8),
                created_at=datetime.fromisoformat(block_data["created_at"]) if block_data.get("created_at") else None,
                namespace=block_data.get("namespace", ""),
                metadata=block_data.get("metadata", {}),
            )
            blocks.append(block)
        
        return blocks
    
    def _parse_redis_block(self, data: Dict, score: float) -> MemoryBlock:
        """解析 Redis 块数据"""
        return MemoryBlock(
            rank=0,
            memory_type=MemoryType(data.get("memory_type", "long_term_vector")),
            title=data.get("title", ""),
            content=data.get("content", ""),
            reason=f"Keyword match, score: {score:.3f}",
            source_refs=[f"keyword:{data.get('id', '')}"],
            confidence=float(score),
            created_at=datetime.fromisoformat(data["created_at"]) if data.get("created_at") else None,
            namespace=data.get("namespace", ""),
            metadata=data.get("metadata", {}),
        )
    
    async def build_inverted_index(
        self,
        blocks: List[MemoryBlock],
        ctx: RequestContext,
    ) -> None:
        """
        构建倒排索引（异步后台任务）
        
        Args:
            blocks: 记忆块列表
            ctx: 请求上下文
        """
        if not self._inverted_index_enabled:
            return
        
        namespace = ctx.to_namespace().to_redis_prefix()
        
        # 为每个块建立倒排索引
        pipe = self.redis_store.pipeline()
        
        for block in blocks:
            keywords = self._extract_keywords(block.content)
            
            for keyword in keywords:
                key = f"inverted:{namespace}:{keyword}"
                # 使用有序集合，score 为重要性分数
                pipe.zadd(key, {block.metadata.get("id", ""): block.confidence})
        
        await pipe.execute()
        logger.info(f"Built inverted index for {len(blocks)} blocks")
