from __future__ import annotations

import time
from typing import cast

import redis
from fastapi import HTTPException


class RedisRateLimiter:
    """Per-tenant fixed-window rate limiter backed by Redis."""

    def __init__(
        self,
        client: redis.Redis,
        *,
        max_requests: int = 60,
        window_seconds: int = 60,
    ) -> None:
        self._client = client
        self._max_requests = max_requests
        self._window_seconds = window_seconds

    def check(self, tenant_id: str) -> None:
        """Increment tenant counter and raise 429 with Retry-After if limit exceeded."""
        now = int(time.time())
        bucket = now // self._window_seconds
        key = f"ratelimit:tenant:{tenant_id}:{bucket}"
        count = cast(int, self._client.incr(key))
        if count == 1:
            self._client.expire(key, self._window_seconds)
        if count > self._max_requests:
            retry_after = max(1, self._window_seconds - (now % self._window_seconds))
            raise HTTPException(
                status_code=429,
                detail="Rate limit exceeded",
                headers={"Retry-After": str(retry_after)},
            )
