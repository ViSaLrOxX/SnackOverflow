from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import HTTPException


class Limiter:
    def __init__(self, limit: int, window: float, name: str) -> None:
        self.limit, self.window, self.name = limit, window, name
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def _trim(self, key: str, now: float) -> deque[float]:
        queue = self.hits[key]
        while queue and now - queue[0] > self.window:
            queue.popleft()
        if not queue:
            self.hits.pop(key, None)
            return deque()
        return queue

    def check(self, key: str) -> None:
        now = time.monotonic()
        queue = self._trim(key, now)
        if len(queue) >= self.limit:
            wait = max(1, int(self.window - (now - queue[0])) + 1)
            raise HTTPException(429, f"Too many wrong {self.name} attempts. Try again in {wait} seconds.",
                                headers={"Retry-After": str(wait)})

    def record(self, key: str) -> None:
        now = time.monotonic()
        self._trim(key, now)
        self.hits[key].append(now)
        if len(self.hits) > 10000:
            for old in list(self.hits)[:1000]:
                self._trim(old, now)

    def refund(self, key: str) -> None:
        queue = self.hits.get(key)
        if queue:
            queue.pop()
            if not queue:
                del self.hits[key]

    def clear(self, key: str) -> None:
        self.hits.pop(key, None)

    def reset(self) -> None:
        self.hits.clear()


def attempt(*guards: tuple[Limiter, str]) -> None:
    for limiter, key in guards:
        limiter.check(key)
    for limiter, key in guards:
        limiter.record(key)


join_by_user = Limiter(5, 600, "invite code")
join_by_ip = Limiter(20, 600, "invite code")
module_by_user = Limiter(5, 600, "module code")
module_by_ip = Limiter(20, 600, "module code")
