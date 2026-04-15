"""
OpenAI LLM 适配器

支持 GPT-3.5/GPT-4 等模型
"""

import time
import logging
from typing import List, Dict, Any, Optional, AsyncIterator

from memory_service.adapters.base import BaseLLMAdapter, LLMResponse, LLMStreamChunk
from memory_service.core.exceptions import BackendUnavailableError


logger = logging.getLogger(__name__)


class OpenAILLMAdapter(BaseLLMAdapter):
    """
    OpenAI LLM 适配器

    特性:
    - 支持 GPT-3.5/GPT-4
    - 流式响应
    - 结构化输出(JSON mode)
    - 自动重试
    - Token计数
    """

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)

        self.api_key = config.get("api_key")
        self.base_url = config.get("base_url", "https://api.openai.com/v1")
        self.organization = config.get("organization")

        if not self.api_key:
            raise ValueError("OpenAI API key is required")

        self._client = None

    async def _get_client(self):
        """获取或创建 OpenAI 客户端"""
        if self._client is None:
            try:
                from openai import AsyncOpenAI

                self._client = AsyncOpenAI(
                    api_key=self.api_key,
                    base_url=self.base_url,
                    organization=self.organization,
                    timeout=self.timeout,
                    max_retries=self.max_retries,
                )

                logger.info(f"Created OpenAI client for model {self.model}")

            except Exception as e:
                logger.error(f"Failed to create OpenAI client: {e}")
                raise BackendUnavailableError(f"OpenAI client creation failed: {e}")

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

            # 构建参数
            params = {
                "model": self.model,
                "messages": messages,
                "temperature": temperature if temperature is not None else self.temperature,
                "max_tokens": max_tokens if max_tokens is not None else self.max_tokens,
            }

            # 添加额外参数
            if "functions" in kwargs:
                params["functions"] = kwargs["functions"]
            if "function_call" in kwargs:
                params["function_call"] = kwargs["function_call"]
            if "response_format" in kwargs:
                params["response_format"] = kwargs["response_format"]

            # 调用 API
            response = await client.chat.completions.create(**params)

            # 解析响应
            choice = response.choices[0]
            content = choice.message.content or ""
            tokens_used = response.usage.total_tokens if response.usage else 0
            finish_reason = choice.finish_reason
            latency_ms = (time.time() - start_time) * 1000

            logger.debug(f"OpenAI generate: model={self.model}, tokens={tokens_used}, latency={latency_ms:.2f}ms")

            return LLMResponse(
                content=content,
                model=self.model,
                tokens_used=tokens_used,
                finish_reason=finish_reason,
                latency_ms=latency_ms,
            )

        except Exception as e:
            logger.error(f"OpenAI generate error: {e}")
            raise BackendUnavailableError(f"OpenAI generation failed: {e}")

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

            # 构建参数
            params = {
                "model": self.model,
                "messages": messages,
                "temperature": temperature if temperature is not None else self.temperature,
                "max_tokens": max_tokens if max_tokens is not None else self.max_tokens,
                "stream": True,
            }

            # 调用 API
            stream = await client.chat.completions.create(**params)

            # 流式返回
            content = ""
            async for chunk in stream:
                if chunk.choices:
                    delta = chunk.choices[0].delta
                    finish_reason = chunk.choices[0].finish_reason

                    if delta.content:
                        content += delta.content
                        yield LLMStreamChunk(
                            content=content,
                            delta=delta.content,
                            finish_reason=None,
                        )

                    if finish_reason:
                        yield LLMStreamChunk(
                            content=content,
                            delta="",
                            finish_reason=finish_reason,
                        )

        except Exception as e:
            logger.error(f"OpenAI generate_stream error: {e}")
            raise BackendUnavailableError(f"OpenAI streaming failed: {e}")

    async def generate_structured(
        self,
        messages: List[Dict[str, str]],
        schema: Dict[str, Any],
        temperature: Optional[float] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        生成结构化输出

        使用 JSON mode 或 function calling
        """
        try:
            client = await self._get_client()

            # 尝试使用 JSON mode (GPT-4-turbo / GPT-3.5-turbo-1106+)
            if self.model in ["gpt-4-turbo", "gpt-4-1106-preview", "gpt-3.5-turbo-1106"]:
                params = {
                    "model": self.model,
                    "messages": messages,
                    "response_format": {"type": "json_object"},
                    "temperature": temperature if temperature is not None else self.temperature,
                }

                response = await client.chat.completions.create(**params)
                content = response.choices[0].message.content

                import json
                return json.loads(content)

            # 回退到 function calling
            else:
                function = {
                    "name": "generate_structured",
                    "description": "Generate structured output",
                    "parameters": schema,
                }

                params = {
                    "model": self.model,
                    "messages": messages,
                    "functions": [function],
                    "function_call": {"name": "generate_structured"},
                    "temperature": temperature if temperature is not None else self.temperature,
                }

                response = await client.chat.completions.create(**params)
                function_call = response.choices[0].message.function_call

                import json
                return json.loads(function_call.arguments)

        except Exception as e:
            logger.error(f"OpenAI generate_structured error: {e}")
            raise BackendUnavailableError(f"OpenAI structured generation failed: {e}")

    async def close(self) -> None:
        """关闭客户端"""
        if self._client is not None:
            await self._client.close()
            self._client = None
            logger.debug("OpenAI client closed")
