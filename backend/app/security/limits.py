"""Per-process sliding-window rate limiter keyed by (user_or_ip, route_template).

Note: limits are in-memory per Uvicorn worker process (single worker per decision C7).
"""

from __future__ import annotations

import threading
import time
from collections import deque

from fastapi import HTTPException, Request


class InMemoryRateLimiter:
    """Sliding-window rate limiter with periodic stale-bucket eviction."""

    def __init__(self, evict_interval_s: float = 300.0) -> None:
        self._buckets: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._evict_interval_s = evict_interval_s
        self._last_evict = time.monotonic()

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()
            self._last_evict = time.monotonic()

    def _evict_stale(self, now: float, cutoff: float) -> None:
        if (now - self._last_evict) < self._evict_interval_s:
            return
        stale_keys = [k for k, q in self._buckets.items() if not q or q[-1] <= cutoff]
        for k in stale_keys:
            del self._buckets[k]
        self._last_evict = now

    def check(self, key: str, max_requests: int, window_seconds: float = 60.0) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            self._evict_stale(now, cutoff)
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
    """Key by authenticated user ID (or client IP) + route template path."""
    route = request.scope.get("route")
    route_path = getattr(route, "path", None) or request.url.path
    user = getattr(request.state, "user", None)
    if user is not None and getattr(user, "id", None):
        return f"user:{user.id}:{route_path}"
    client_host = request.client.host if request.client else "unknown"
    return f"ip:{client_host}:{route_path}"


def enforce_rate_limit(request: Request, max_per_minute: int) -> None:
    """Enforce a per-minute sliding window limit on the current request."""
    limiter.check(rate_limit_key(request), max_requests=max_per_minute, window_seconds=60.0)
