"""
Ollama Reranker 适配器

支持两种重排模式：
1) bi_encoder: 对 query/doc 分别向量化，再用余弦排序
2) cross_encoder: 使用 reranker 模型对 (query, doc) 直接打分
"""

import logging
import re
import numpy as np
from typing import List, Dict, Any, Optional

from memory_service.adapters.base import BaseRerankerAdapter
from memory_service.core.exceptions import BackendUnavailableError


logger = logging.getLogger(__name__)


class OllamaRerankerAdapter(BaseRerankerAdapter):
    """
    Ollama Reranker 适配器

    默认使用 embedding 模型计算余弦相似度进行重排序。
    若配置 rerank_mode=cross_encoder（或 auto 且模型名包含 reranker），
    则走交叉编码打分路径。
    """

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)

        self.base_url = config.get("base_url", "http://localhost:11434")
        self.embedding_model = (
            config.get("embedding_model") or config.get("model") or "nomic-embed-text"
        )
        self.timeout = float(config.get("timeout_seconds", 120.0))
        self.rerank_mode = str(config.get("rerank_mode", "bi_encoder")).lower()
        self.cross_encoder_max_length = int(config.get("cross_encoder_max_length", 1024))
        self._client = None

    async def _get_client(self):
        if self._client is None:
            try:
                import httpx
                self._client = httpx.AsyncClient(
                    base_url=self.base_url,
                    timeout=self.timeout,
                    trust_env=False,  # avoid proxying localhost Ollama
                )
                logger.info(f"Created Ollama reranker client: {self.embedding_model}")
            except Exception as e:
                raise BackendUnavailableError(f"Ollama client creation failed: {e}")
        return self._client

    async def _embed(self, text: str) -> List[float]:
        """生成向量"""
        try:
            client = await self._get_client()
            response = await client.post("/api/embeddings", json={
                "model": self.embedding_model,
                "prompt": text,
            })
            response.raise_for_status()
            data = response.json()
            return data.get("embedding", [])
        except Exception as e:
            logger.error(f"Ollama embedding error: {e}")
            raise BackendUnavailableError(f"Ollama embedding failed: {e}")

    def _cosine_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        """计算余弦相似度"""
        arr1 = np.array(vec1)
        arr2 = np.array(vec2)
        denom = float(np.linalg.norm(arr1) * np.linalg.norm(arr2))
        if denom == 0:
            return 0.0
        return float(np.dot(arr1, arr2) / denom)

    def _effective_mode(self) -> str:
        if self.rerank_mode == "auto":
            model_name = self.embedding_model.lower()
            return "cross_encoder" if "reranker" in model_name else "bi_encoder"
        return self.rerank_mode

    def _format_cross_encoder_prompt(self, query: str, document: str) -> str:
        # 要求模型仅输出一个 0-1 分数，便于稳定解析
        return (
            "You are a reranker. Score the relevance of the document to the query.\n"
            "Return ONLY one float number between 0 and 1. No explanation.\n\n"
            f"Query: {query}\n"
            f"Document: {document}\n"
            "Score:"
        )

    def _parse_score(self, text: str) -> float:
        m = re.search(r"-?\d+(?:\.\d+)?", text or "")
        if not m:
            return 0.0
        score = float(m.group(0))
        # 容忍 0-100 输出
        if score > 1.0 and score <= 100.0:
            score = score / 100.0
        return max(0.0, min(1.0, score))

    async def _cross_encode_score(self, query: str, document: str) -> float:
        # 1) 首选生成式打分（更接近交叉编码打分行为）
        try:
            client = await self._get_client()
            doc = document[: self.cross_encoder_max_length * 4]
            prompt = self._format_cross_encoder_prompt(query, doc)
            response = await client.post(
                "/api/generate",
                json={
                    "model": self.embedding_model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {
                        "temperature": 0,
                        "num_predict": 8,
                    },
                },
            )
            response.raise_for_status()
            data = response.json()
            score = self._parse_score(data.get("response", ""))
            if score > 0:
                return score
        except Exception as e:
            logger.warning(f"Cross-encoder generate scoring failed, fallback to pair-embed: {e}")

        # 2) 回退：pair 文本向量与 query 向量相似度（确保流程可用）
        try:
            pair_text = f"Query: {query}\nDocument: {document}"
            query_vec = await self._embed(query)
            pair_vec = await self._embed(pair_text[: self.cross_encoder_max_length * 4])
            return self._cosine_similarity(query_vec, pair_vec)
        except Exception as e:
            logger.warning(f"Cross-encoder pair-embed fallback failed, score=0: {e}")
            return 0.0

    async def _rerank_bi_encoder(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_k: Optional[int],
    ) -> List[Dict[str, Any]]:
        query_vec = await self._embed(query)
        scored_docs = []
        for doc in documents:
            text = doc.get("text") or doc.get("content", "")
            if not text:
                continue
            doc_vec = await self._embed(text)
            score = self._cosine_similarity(query_vec, doc_vec)
            scored_docs.append({**doc, "_rerank_score": score})
        scored_docs.sort(key=lambda x: x["_rerank_score"], reverse=True)
        k = top_k if top_k is not None else self.top_k
        return scored_docs[:k]

    async def _rerank_cross_encoder(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_k: Optional[int],
    ) -> List[Dict[str, Any]]:
        scored_docs = []
        for doc in documents:
            text = doc.get("text") or doc.get("content", "")
            if not text:
                continue
            score = await self._cross_encode_score(query, text)
            scored_docs.append({**doc, "_rerank_score": score})
        scored_docs.sort(key=lambda x: x["_rerank_score"], reverse=True)
        k = top_k if top_k is not None else self.top_k
        return scored_docs[:k]

    async def rerank(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_k: int = None
    ) -> List[Dict[str, Any]]:
        """
        重排序文档

        根据配置模式执行重排
        """
        try:
            mode = self._effective_mode()
            if mode == "cross_encoder":
                return await self._rerank_cross_encoder(query, documents, top_k)
            return await self._rerank_bi_encoder(query, documents, top_k)

        except Exception as e:
            logger.error(f"Ollama rerank error: {e}")
            raise BackendUnavailableError(f"Ollama reranking failed: {e}")

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None
