"""Per-client rate limit and daily spending cap for the public demo (in memory)."""

import threading
import time
from collections import defaultdict, deque
from datetime import UTC, datetime


class RateLimiter:
    def __init__(self, per_minute: int, clock=time.monotonic):
        self.per_minute, self.clock = per_minute, clock
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, client: str) -> bool:
        now = self.clock()
        with self._lock:
            if len(self._hits) > 10_000:  # forget idle clients
                for key in [k for k, d in self._hits.items() if not d or d[-1] <= now - 60]:
                    del self._hits[key]
            hits = self._hits[client]
            while hits and hits[0] <= now - 60:
                hits.popleft()
            if len(hits) >= self.per_minute:
                return False
            hits.append(now)
            return True


class DailyBudget:
    def __init__(self, usd: float, today=lambda: datetime.now(UTC).date()):
        self.usd, self.today = usd, today
        self._day, self._spent = today(), 0.0
        self._lock = threading.Lock()

    def _roll(self) -> None:
        if self.today() != self._day:
            self._day, self._spent = self.today(), 0.0

    def left(self) -> bool:
        with self._lock:
            self._roll()
            return self._spent < self.usd

    def add(self, usd: float) -> None:
        with self._lock:
            self._roll()
            self._spent += usd
