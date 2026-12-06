from __future__ import annotations

import asyncio
import random
import time
from collections.abc import Awaitable, Callable


class CircuitOpenError(RuntimeError):
    """Raised when the upstream provider circuit breaker is open."""


class CircuitBreaker:
    """Three-state circuit breaker (closed -> open -> half-open)."""

    def __init__(
        self,
        *,
        failure_threshold: int = 3,
        recovery_timeout_seconds: float = 30.0,
    ) -> None:
        self._failure_threshold = failure_threshold
        self._recovery_timeout = recovery_timeout_seconds
        self._failures = 0
        self._opened_at: float | None = None

    @property
    def state(self) -> str:
        if self._opened_at is None:
            return "closed"
        if (time.monotonic() - self._opened_at) >= self._recovery_timeout:
            return "half_open"
        return "open"

    def allow_request(self) -> bool:
        return self.state != "open"

    def record_success(self) -> None:
        self._failures = 0
        self._opened_at = None

    def record_failure(self) -> None:
        self._failures += 1
        if self._failures >= self._failure_threshold:
            self._opened_at = time.monotonic()


async def retry_with_jitter[T](
    fn: Callable[[], Awaitable[T]],
    *,
    max_retries: int = 2,
    base_delay_seconds: float = 0.05,
    breaker: CircuitBreaker | None = None,
    semaphore: asyncio.Semaphore | None = None,
) -> T:
    """Execute an async call with bounded concurrency, circuit breaker, and jittered backoff."""
    if breaker is not None and not breaker.allow_request():
        raise CircuitOpenError("Upstream provider circuit breaker is open")

    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            if semaphore is not None:
                async with semaphore:
                    result = await fn()
            else:
                result = await fn()
            if breaker is not None:
                breaker.record_success()
            return result
        except CircuitOpenError:
            raise
        except Exception as exc:
            last_exc = exc
            if breaker is not None:
                breaker.record_failure()
            if attempt < max_retries:
                jitter = random.uniform(0.5, 1.5)
                await asyncio.sleep(base_delay_seconds * (2**attempt) * jitter)

    assert last_exc is not None
    raise last_exc
