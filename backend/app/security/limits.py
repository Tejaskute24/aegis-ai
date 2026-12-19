"""Lightweight per-user/IP rate limiter with zero external runtime requirement."""

from __future__ import annotations

import threading
import time
from collections import deque

from fastapi import HTTPException, Request


class InMemoryRateLimiter:
    """Sliding-window rate limiter keyed by authenticated user ID or client IP."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()

    def check(self, key: str, max_requests: int, window_seconds: float = 60.0) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._buckets.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= max_requests:
                raise HTTPException(
                    status_code=429,
                    detail="Rate limit exceeded. Please retry later.",
                )
            bucket.append(now)


limiter = InMemoryRateLimiter()


def rate_limit_key(request: Request) -> str:
    """Prefer authenticated user ID; fall back to client host IP."""
    user = getattr(request.state, "user", None)
    if user is not None and getattr(user, "id", None):
        return f"user:{user.id}:{request.url.path}"
    client_host = request.client.host if request.client else "unknown"
    return f"ip:{client_host}:{request.url.path}"


def enforce_rate_limit(request: Request, max_per_minute: int) -> None:
    """Enforce a per-minute sliding window limit on the current request."""
    limiter.check(rate_limit_key(request), max_requests=max_per_minute, window_seconds=60.0)
