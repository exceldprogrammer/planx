"""A small in-memory rate limiter to slow down password guessing.

Good for one server. When planx runs on several servers, swap this for Redis (Upstash has a free tier).
"""

import time
from collections import defaultdict, deque
from threading import Lock


class RateLimiter:
    def __init__(self, limit: int, window_seconds: int):
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] > self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


login_limiter = RateLimiter(limit=10, window_seconds=15 * 60)
email_limiter = RateLimiter(limit=20, window_seconds=15 * 60)
signup_limiter = RateLimiter(limit=5, window_seconds=60 * 60)
reset_limiter = RateLimiter(limit=5, window_seconds=60 * 60)
