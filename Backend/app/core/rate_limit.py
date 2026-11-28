"""Enquiry rate limiting behind a small interface.

Phase 1 uses an in-process fixed window. It is deliberately **per process**:
a multi-worker deployment keeps one counter per worker, and a restart clears
them. The production boundary is Cloudflare edge limiting plus a durable store
(Postgres or managed Redis); D-RATE-LIMIT remains open in docs/design.md. No
rate-limit table is added without that approval.
"""

from __future__ import annotations

import asyncio
import math
import time
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    limit: int
    remaining: int
    reset_after: int
    retry_after: int


class RateLimiter(Protocol):
    async def consume(
        self, key: str, *, limit: int, window_seconds: int
    ) -> RateLimitDecision: ...


@dataclass
class _Window:
    reset_at: float
    count: int


class FixedWindowRateLimiter:
    """Thread-safe within one event loop; state is never persisted."""

    def __init__(self, *, max_keys: int = 10_000) -> None:
        self._windows: dict[str, _Window] = {}
        self._lock = asyncio.Lock()
        self._max_keys = max_keys

    @staticmethod
    def _prune_expired(
        windows: dict[str, _Window], now: float, max_keys: int
    ) -> None:
        if len(windows) <= max_keys:
            return
        for key in [key for key, window in windows.items() if window.reset_at <= now]:
            windows.pop(key, None)

    async def consume(
        self, key: str, *, limit: int, window_seconds: int
    ) -> RateLimitDecision:
        if limit < 1 or window_seconds < 1:
            raise ValueError("limit and window_seconds must be positive")
        now = time.monotonic()
        async with self._lock:
            self._prune_expired(self._windows, now, self._max_keys)
            window = self._windows.get(key)
            if window is None or now >= window.reset_at:
                window = _Window(reset_at=now + window_seconds, count=0)
                self._windows[key] = window
            window.count += 1
            allowed = window.count <= limit
            remaining = max(0, limit - window.count)
            reset_after = max(1, math.ceil(window.reset_at - now))
        return RateLimitDecision(
            allowed=allowed,
            limit=limit,
            remaining=remaining,
            reset_after=reset_after,
            retry_after=reset_after,
        )

    def reset(self) -> None:
        """Clear all counters; used by tests and manual operations."""
        self._windows.clear()


def rate_limit_headers(*decisions: RateLimitDecision) -> dict[str, str]:
    """Headers for a successful response: the strictest active window."""
    if not decisions:
        return {}
    return {
        "RateLimit-Limit": str(min(item.limit for item in decisions)),
        "RateLimit-Remaining": str(min(item.remaining for item in decisions)),
        "RateLimit-Reset": str(max(item.reset_after for item in decisions)),
    }


def denied_headers(decision: RateLimitDecision) -> dict[str, str]:
    return {
        "Retry-After": str(decision.retry_after),
        "RateLimit-Limit": str(decision.limit),
        "RateLimit-Remaining": str(decision.remaining),
        "RateLimit-Reset": str(decision.reset_after),
    }
