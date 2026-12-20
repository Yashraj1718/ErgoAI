"""
In-memory sliding-window rate limiter.

Good enough for one API process. With several processes or servers each
would keep its own counts, so a shared store (Redis INCR + EXPIRE) would
replace this class behind the same `hit()` interface.
"""

import math
import threading
import time
from collections import defaultdict, deque

from app.errors import ApiError


class RateLimiter:
    def __init__(self, clock=time.monotonic):
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()  # FastAPI runs sync routes in a thread pool
        self._clock = clock

    def hit(self, key: str, limit: int, window_seconds: float) -> None:
        """Records one attempt; raises 429 if `limit` was already reached."""
        now = self._clock()
        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] <= now - window_seconds:
                hits.popleft()
            if len(hits) >= limit:
                retry_after = math.ceil(hits[0] + window_seconds - now)
                raise ApiError(429, "rate_limited",
                               f"Too many attempts. Try again in {retry_after} seconds.",
                               headers={"Retry-After": str(retry_after)})
            hits.append(now)

    def reset(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()

# name: (limit, window in seconds)
LIMITS = {
    "login_ip": (5, 60),
    "login_email": (10, 3600),
    "register_ip": (5, 3600),
    "assistant_user": (30, 3600),
    "tip_refresh_user": (5, 86400),
}


def enforce(name: str, key: str) -> None:
    limit, window = LIMITS[name]
    limiter.hit(f"{name}:{key}", limit, window)
