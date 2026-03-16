"""Tests for rate limiter."""

from __future__ import annotations

import asyncio
import time

import pytest

from d2eval.scraper.rate_limiter import RateLimiter


@pytest.mark.asyncio
async def test_rate_limiter_basic():
    """Ensure rate limiter allows first request immediately."""
    limiter = RateLimiter(max_requests=1, per_seconds=1.0)
    start = time.monotonic()
    await limiter.acquire()
    elapsed = time.monotonic() - start
    assert elapsed < 0.1  # First request should be instant


@pytest.mark.asyncio
async def test_rate_limiter_throttles():
    """Ensure rate limiter throttles subsequent requests."""
    limiter = RateLimiter(max_requests=1, per_seconds=1.0)
    await limiter.acquire()  # First request

    start = time.monotonic()
    await limiter.acquire()  # Second request should wait ~1s
    elapsed = time.monotonic() - start
    assert elapsed >= 0.8  # Should have waited approximately 1 second
