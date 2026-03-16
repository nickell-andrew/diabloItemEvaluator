"""Token bucket rate limiter for scraping."""

from __future__ import annotations

import asyncio
import time


class RateLimiter:
    """Async token bucket rate limiter.

    Ensures at most `max_requests` requests per `per_seconds` window.
    """

    def __init__(self, max_requests: int, per_seconds: float):
        self.max_requests = max_requests
        self.per_seconds = per_seconds
        self._tokens = float(max_requests)
        self._last_refill = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        """Wait until a request token is available."""
        async with self._lock:
            while True:
                self._refill()
                if self._tokens >= 1.0:
                    self._tokens -= 1.0
                    return
                # Calculate wait time for next token
                wait_time = (1.0 - self._tokens) * (self.per_seconds / self.max_requests)
                await asyncio.sleep(wait_time)

    def _refill(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_refill
        self._tokens = min(
            float(self.max_requests),
            self._tokens + elapsed * (self.max_requests / self.per_seconds),
        )
        self._last_refill = now
