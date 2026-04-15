"""
Ollama LLM 适配器

支持本地开源模型
"""

import time
import logging
import json
from typing import List, Dict, Any, Optional, AsyncIterator

from memory_service.adapters.base import BaseLLMAdapter, LLMResponse, LLMStreamChunk
from memory_service.core.exceptions import BackendUnavailableError


logger = logging.getLogger(__name__)


class OllamaLLMAdapter(BaseLLMAdapter):
    """
    Ollama LLM 适配器

    特性:
    - 支持本地开源模型 (Llama 2, Mistral, etc.)
    - 流式响应
    - 无需 API key
    - 快速推理
    """

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)

        self.base_url = config.get("base_url", "http://localhost:11434")
        self.model = config.get("model", "llama2")
        self.num_ctx = config.get("num_ctx", 4096)  # 上下文窗口

        self._client = None

    async def _get_client(self):
        """获取或创建 Ollama 客户端"""
        if self._client is None:
            try:
                import httpx

                self._client = httpx.AsyncClient(
                    base_url=self.base_url,
                    timeout=self.timeout,
                    trust_env=False,  # avoid proxying localhost Ollama
                )

                logger.info(f"Created Ollama client for model {self.model}")

            except Exception as e:
                logger.error(f"Failed to create Ollama client: {e}")
                raise BackendUnavailableError(f"Ollama client creation failed: {e}")

        return self._client

    async def generate(
        self,
        messages: List[Dict[str, str]],
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        **kwargs
    ) -> LLMResponse:
        """生成文本"""
        start_time = time.time()

        try:
            client = await self._get_client()

            # 构建请求
            payload = {
                "model": self.model,
                "messages": messages,
                "stream": False,
                "options": {
                    "temperature": temperature if temperature is not None else self.temperature,
                    "num_predict": max_tokens if max_tokens is not None else self.max_tokens,
                },
            }

            # 调用 API
            response = await client.post("/api/chat", json=payload)
            response.raise_for_status()

            data = response.json()

            # 解析响应
            content = data.get("message", {}).get("content", "")
            tokens_used = data.get("prompt_eval_count", 0) + data.get("eval_count", 0)
            finish_reason = data.get("done_reason", "stop")
            latency_ms = (time.time() - start_time) * 1000

            logger.debug(f"Ollama generate: model={self.model}, tokens={tokens_used}, latency={latency_ms:.2f}ms")

            return LLMResponse(
                content=content,
                model=self.model,
                tokens_used=tokens_used,
                finish_reason=finish_reason,
                latency_ms=latency_ms,
            )

        except Exception as e:
            logger.error(f"Ollama generate error: {e}")
            raise BackendUnavailableError(f"Ollama generation failed: {e}")

    async def generate_stream(
        self,
        messages: List[Dict[str, str]],
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        **kwargs
    ) -> AsyncIterator[LLMStreamChunk]:
        """流式生成文本"""
        try:
            client = await self._get_client()

            # 构建请求
            payload = {
                "model": self.model,
                "messages": messages,
                "stream": True,
                "options": {
                    "temperature": temperature if temperature is not None else self.temperature,
                    "num_predict": max_tokens if max_tokens is not None else self.max_tokens,
                },
            }

            # 调用 API
            async with client.stream("POST", "/api/chat", json=payload) as response:
                response.raise_for_status()

                content = ""
                async for line in response.aiter_lines():
                    if line.strip():
                        data = json.loads(line)

                        if "message" in data:
                            delta = data["message"].get("content", "")
                            if delta:
                                content += delta
                                yield LLMStreamChunk(
                                    content=content,
                                    delta=delta,
                                    finish_reason=None,
                                )

                        if data.get("done"):
                            yield LLMStreamChunk(
                                content=content,
                                delta="",
                                finish_reason="stop",
                            )

        except Exception as e:
            logger.error(f"Ollama generate_stream error: {e}")
            raise BackendUnavailableError(f"Ollama streaming failed: {e}")

    async def generate_structured(
        self,
        messages: List[Dict[str, str]],
        schema: Dict[str, Any],
        temperature: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        生成结构化输出

        使用 prompt engineering 让模型返回 JSON
        """
        try:
            # 添加 JSON 输出指令
            json_instruction = f"""
You must respond with a valid JSON object that conforms to the following schema:

{json.dumps(schema, indent=2)}

Respond ONLY with the JSON object, no additional text.
"""

            enhanced_messages = [
                {"role": "system", "content": "You are a helpful assistant that always responds with valid JSON."},
                *messages,
                {"role": "user", "content": json_instruction},
            ]

            # 生成响应
            response = await self.generate(
                messages=enhanced_messages,
                temperature=temperature,
            )

            # 解析 JSON
            import json
            return json.loads(response.content.strip())

        except Exception as e:
            logger.error(f"Ollama generate_structured error: {e}")
            raise BackendUnavailableError(f"Ollama structured generation failed: {e}")

    async def close(self) -> None:
        """关闭客户端"""
        if self._client is not None:
            await self._client.aclose()
            self._client = None
            logger.debug("Ollama client closed")
