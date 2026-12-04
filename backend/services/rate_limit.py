"""In-memory sliding-window rate limiter for auth and assistant endpoints."""

import os
import threading
import time
from collections import defaultdict, deque
from fastapi import HTTPException, Request


class SlidingWindowRateLimiter:
    def __init__(self):
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, max_requests: int, window_seconds: int) -> None:
        if os.getenv("CAMPUSPILOT_RATE_LIMIT_ENABLED", "true").lower() == "false":
            return

        now = time.monotonic()
        cutoff = now - window_seconds

        with self._lock:
            dq = self._buckets[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= max_requests:
                raise HTTPException(
                    status_code=429,
                    detail="Too many requests. Please wait a moment and try again.",
                )
            dq.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()


def make_rate_limit_dependency(bucket: str, max_requests: int, window_seconds: int):
    def _limit(request: Request) -> None:
        client_host = request.client.host if request.client else "unknown"
        rate_limiter.check(f"{bucket}:{client_host}", max_requests, window_seconds)

    return _limit
