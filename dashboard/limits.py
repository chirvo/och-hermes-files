"""A tiny fixed-window limiter. In-process on purpose: one dashboard, one box.

Reveals are the thing worth limiting — every other endpoint is either a read of
files the customer already owns or a write they had to authenticate for.
"""

from __future__ import annotations

import time


class Window:
    def __init__(self, limit: int, seconds: int, clock=time.monotonic):
        self.limit = limit
        self.seconds = seconds
        self.clock = clock
        self.hits: dict[str, list[float]] = {}

    def allow(self, key: str) -> bool:
        now = self.clock()
        bucket = [t for t in self.hits.get(key, []) if now - t < self.seconds]
        if len(bucket) >= self.limit:
            self.hits[key] = bucket
            return False
        bucket.append(now)
        self.hits[key] = bucket
        return True

    def retry_after(self, key: str) -> int:
        bucket = self.hits.get(key, [])
        if not bucket:
            return 0
        return max(0, int(self.seconds - (self.clock() - bucket[0])))
