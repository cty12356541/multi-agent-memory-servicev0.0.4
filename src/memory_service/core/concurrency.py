"""
并发控制模块

提供：
- 速率限制
- 重试机制
- 信号量管理
- 超时控制
"""

import asyncio
import time
from functools import wraps
from typing import Any, Callable, Dict, Optional, TypeVar
from dataclasses import dataclass, field

from .exceptions import RateLimitError, TimeoutError


T = TypeVar("T")


@dataclass
class RateLimiter:
    """
    令牌桶速率限制器
    
    Usage:
        limiter = RateLimiter(rate=10, capacity=20)
        await limiter.acquire()
    """
    rate: float  # 每秒令牌数
    capacity: float  # 桶容量
    tokens: float = field(init=False)
    last_update: float = field(init=False)
    _lock: asyncio.Lock = field(init=False, default_factory=asyncio.Lock)
    
    def __post_init__(self):
        self.tokens = self.capacity
        self.last_update = time.monotonic()
    
    async def acquire(self, tokens: float = 1.0) -> None:
        """获取令牌，如果不足则等待"""
        async with self._lock:
            while True:
                now = time.monotonic()
                elapsed = now - self.last_update
                self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
                self.last_update = now
                
                if self.tokens >= tokens:
                    self.tokens -= tokens
                    return
                
                # 计算等待时间
                wait_time = (tokens - self.tokens) / self.rate
                await asyncio.sleep(wait_time)
    
    def try_acquire(self, tokens: float = 1.0) -> bool:
        """尝试获取令牌，立即返回"""
        now = time.monotonic()
        elapsed = now - self.last_update
        self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
        self.last_update = now
        
        if self.tokens >= tokens:
            self.tokens -= tokens
            return True
        return False


@dataclass
class RetryConfig:
    """重试配置"""
    max_retries: int = 3
    base_delay: float = 1.0  # 基础延迟（秒）
    max_delay: float = 60.0  # 最大延迟
    exponential_base: float = 2.0  # 指数基数
    jitter: bool = True  # 是否添加随机抖动
    exceptions: tuple = (Exception,)  # 需要重试的异常类型
    
    def get_delay(self, attempt: int) -> float:
        """计算第 attempt 次重试的延迟"""
        delay = self.base_delay * (self.exponential_base ** attempt)
        delay = min(delay, self.max_delay)
        if self.jitter:
            import random
            delay *= (0.5 + random.random() * 0.5)
        return delay


async def retry_async(
    func: Callable[..., T],
    config: Optional[RetryConfig] = None,
    **kwargs,
) -> T:
    """
    异步重试装饰器
    
    Usage:
        result = await retry_async(my_func, config=RetryConfig(max_retries=3))
    """
    if config is None:
        config = RetryConfig()
    
    last_exception = None
    for attempt in range(config.max_retries + 1):
        try:
            return await func(**kwargs)
        except config.exceptions as e:
            last_exception = e
            if attempt < config.max_retries:
                delay = config.get_delay(attempt)
                await asyncio.sleep(delay)
    
    raise last_exception


def create_semaphore(limit: int, name: Optional[str] = None) -> asyncio.Semaphore:
    """创建信号量"""
    return asyncio.Semaphore(limit)


class ConcurrentLimiter:
    """
    并发限制器
    
    管理多个信号量，用于控制不同类型的并发操作
    """
    
    def __init__(self):
        self._semaphores: Dict[str, asyncio.Semaphore] = {}
        self._rate_limiters: Dict[str, RateLimiter] = {}
    
    def register_semaphore(self, name: str, limit: int) -> None:
        """注册信号量"""
        self._semaphores[name] = asyncio.Semaphore(limit)
    
    def register_rate_limiter(self, name: str, rate: float, capacity: float) -> None:
        """注册速率限制器"""
        self._rate_limiters[name] = RateLimiter(rate=rate, capacity=capacity)
    
    async def acquire(self, name: str) -> asyncio.Semaphore:
        """获取信号量"""
        if name not in self._semaphores:
            raise ValueError(f"Semaphore '{name}' not registered")
        await self._semaphores[name].acquire()
        return self._semaphores[name]
    
    def release(self, name: str) -> None:
        """释放信号量"""
        if name in self._semaphores:
            self._semaphores[name].release()
    
    async def acquire_rate_limit(self, name: str, tokens: float = 1.0) -> None:
        """获取速率限制"""
        if name not in self._rate_limiters:
            raise ValueError(f"Rate limiter '{name}' not registered")
        await self._rate_limiters[name].acquire(tokens)
    
    def context(self, name: str):
        """上下文管理器"""
        return ConcurrentContext(self, name)


class ConcurrentContext:
    """并发上下文管理器"""
    
    def __init__(self, limiter: ConcurrentLimiter, name: str):
        self.limiter = limiter
        self.name = name
        self._semaphore = None
    
    async def __aenter__(self):
        self._semaphore = await self.limiter.acquire(self.name)
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self._semaphore:
            self.limiter.release(self.name)


class TimeoutManager:
    """
    超时管理器
    
    Usage:
        async with TimeoutManager(30.0):
            await some_operation()
    """
    
    def __init__(self, timeout: float, operation: str = "operation"):
        self.timeout = timeout
        self.operation = operation
    
    async def __aenter__(self):
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass
    
    async def execute(self, coro: Any) -> Any:
        """执行带超时的协程"""
        try:
            return await asyncio.wait_for(coro, timeout=self.timeout)
        except asyncio.TimeoutError:
            raise TimeoutError(
                f"{self.operation} timed out after {self.timeout}s",
                operation=self.operation,
            )


async def gather_with_concurrency(
    limit: int,
    *coros,
    return_exceptions: bool = False,
):
    """
    限制并发数的 gather
    
    Usage:
        results = await gather_with_concurrency(5, coro1, coro2, coro3)
    """
    semaphore = asyncio.Semaphore(limit)
    
    async def wrapped_coro(coro):
        async with semaphore:
            try:
                return await coro
            except Exception as e:
                if return_exceptions:
                    return e
                raise
    
    return await asyncio.gather(
        *(wrapped_coro(coro) for coro in coros),
        return_exceptions=return_exceptions,
    )
