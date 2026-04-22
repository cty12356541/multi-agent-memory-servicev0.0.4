"""Unit tests for memory_service.core.concurrency module."""

import asyncio
import time

import pytest

from memory_service.core.concurrency import (
    ConcurrentLimiter,
    ConcurrentContext,
    RateLimiter,
    RetryConfig,
    TimeoutManager,
    create_semaphore,
    gather_with_concurrency,
    retry_async,
)
from memory_service.core.exceptions import TimeoutError


# ---------------------------------------------------------------------------
# RateLimiter
# ---------------------------------------------------------------------------

class TestRateLimiter:
    def test_initial_tokens_equal_capacity(self):
        rl = RateLimiter(rate=10, capacity=5)
        assert rl.tokens == 5

    def test_try_acquire_within_capacity(self):
        rl = RateLimiter(rate=1, capacity=5)
        assert rl.try_acquire() is True
        assert rl.tokens == pytest.approx(4, abs=0.1)

    def test_try_acquire_exhausts_capacity(self):
        rl = RateLimiter(rate=1, capacity=2)
        assert rl.try_acquire() is True
        assert rl.try_acquire() is True
        assert rl.try_acquire() is False

    @pytest.mark.asyncio
    async def test_async_acquire_within_capacity(self):
        rl = RateLimiter(rate=100, capacity=10)
        await rl.acquire(1)
        assert rl.tokens < 10

    @pytest.mark.asyncio
    async def test_tokens_refill_over_time(self):
        rl = RateLimiter(rate=1000, capacity=10)
        rl.try_acquire(10)  # drain
        assert rl.tokens < 1
        await asyncio.sleep(0.05)
        assert rl.try_acquire() is True


# ---------------------------------------------------------------------------
# RetryConfig
# ---------------------------------------------------------------------------

class TestRetryConfig:
    def test_default_max_retries(self):
        rc = RetryConfig()
        assert rc.max_retries == 3

    def test_delay_increases_with_attempt(self):
        rc = RetryConfig(jitter=False)
        d0 = rc.get_delay(0)
        d1 = rc.get_delay(1)
        d2 = rc.get_delay(2)
        assert d0 < d1 < d2

    def test_delay_capped_at_max(self):
        rc = RetryConfig(base_delay=1000, max_delay=60, jitter=False)
        d = rc.get_delay(10)
        assert d <= 60

    def test_jitter_produces_variance(self):
        rc = RetryConfig(jitter=True, base_delay=1.0, max_delay=100)
        delays = {rc.get_delay(2) for _ in range(50)}
        assert len(delays) > 1  # randomness should produce different values


# ---------------------------------------------------------------------------
# retry_async
# ---------------------------------------------------------------------------

class TestRetryAsync:
    @pytest.mark.asyncio
    async def test_succeeds_immediately(self):
        call_count = 0

        async def ok(**kwargs):
            nonlocal call_count
            call_count += 1
            return "done"

        result = await retry_async(ok)
        assert result == "done"
        assert call_count == 1

    @pytest.mark.asyncio
    async def test_retries_then_succeeds(self):
        attempts = 0

        async def flaky(**kwargs):
            nonlocal attempts
            attempts += 1
            if attempts < 3:
                raise ConnectionError("fail")
            return "ok"

        config = RetryConfig(max_retries=3, jitter=False, exceptions=(ConnectionError,))
        result = await retry_async(flaky, config=config)
        assert result == "ok"
        assert attempts == 3

    @pytest.mark.asyncio
    async def test_raises_after_exhausting_retries(self):
        async def always_fail(**kwargs):
            raise ValueError("nope")

        config = RetryConfig(max_retries=2, jitter=False, exceptions=(ValueError,))
        with pytest.raises(ValueError, match="nope"):
            await retry_async(always_fail, config=config)


# ---------------------------------------------------------------------------
# create_semaphore
# ---------------------------------------------------------------------------

class TestCreateSemaphore:
    def test_returns_semaphore(self):
        sem = create_semaphore(5)
        assert isinstance(sem, asyncio.Semaphore)


# ---------------------------------------------------------------------------
# ConcurrentLimiter
# ---------------------------------------------------------------------------

class TestConcurrentLimiter:
    def test_register_and_acquire_semaphore(self):
        limiter = ConcurrentLimiter()
        limiter.register_semaphore("db", 2)
        assert "db" in limiter._semaphores

    def test_acquire_unregistered_raises(self):
        limiter = ConcurrentLimiter()

        async def _try():
            await limiter.acquire("missing")

        with pytest.raises(ValueError, match="not registered"):
            asyncio.get_event_loop().run_until_complete(_try())

    @pytest.mark.asyncio
    async def test_acquire_release_cycle(self):
        limiter = ConcurrentLimiter()
        limiter.register_semaphore("test", 1)
        sem = await limiter.acquire("test")
        limiter.release("test")
        # Should be able to acquire again
        await limiter.acquire("test")

    def test_register_rate_limiter(self):
        limiter = ConcurrentLimiter()
        limiter.register_rate_limiter("api", rate=10, capacity=20)
        assert "api" in limiter._rate_limiters

    @pytest.mark.asyncio
    async def test_acquire_rate_limit_unregistered_raises(self):
        limiter = ConcurrentLimiter()
        with pytest.raises(ValueError, match="not registered"):
            await limiter.acquire_rate_limit("missing")

    @pytest.mark.asyncio
    async def test_context_manager(self):
        limiter = ConcurrentLimiter()
        limiter.register_semaphore("ctx", 1)
        async with limiter.context("ctx"):
            pass  # acquire + release succeed


# ---------------------------------------------------------------------------
# TimeoutManager
# ---------------------------------------------------------------------------

class TestTimeoutManager:
    @pytest.mark.asyncio
    async def test_fast_coroutine_succeeds(self):
        tm = TimeoutManager(timeout=5.0, operation="test")

        async def quick():
            return 42

        result = await tm.execute(quick())
        assert result == 42

    @pytest.mark.asyncio
    async def test_slow_coroutine_raises_timeout(self):
        tm = TimeoutManager(timeout=0.01, operation="slow_op")

        async def blocker():
            await asyncio.sleep(10)
            return "never"

        with pytest.raises(TimeoutError) as exc_info:
            await tm.execute(blocker())
        assert "slow_op" in exc_info.value.details.get("operation", "")


# ---------------------------------------------------------------------------
# gather_with_concurrency
# ---------------------------------------------------------------------------

class TestGatherWithConcurrency:
    @pytest.mark.asyncio
    async def test_all_results_returned(self):
        async def coro(n):
            return n * 2

        results = await gather_with_concurrency(3, coro(1), coro(2), coro(3))
        assert results == [2, 4, 6]

    @pytest.mark.asyncio
    async def test_return_exceptions(self):
        async def fail():
            raise ValueError("boom")

        results = await gather_with_concurrency(
            2, asyncio.sleep(0), fail(), return_exceptions=True
        )
        assert isinstance(results[1], ValueError)

    @pytest.mark.asyncio
    async def test_concurrency_limit_respected(self):
        peak = 0
        current = 0

        async def tracked():
            nonlocal peak, current
            current += 1
            peak = max(peak, current)
            await asyncio.sleep(0.05)
            current -= 1
            return True

        await gather_with_concurrency(2, *[tracked() for _ in range(6)])
        assert peak <= 2
