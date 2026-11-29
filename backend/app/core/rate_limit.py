"""In-process sliding-window rate limiting (SEC-08).

Limits are per process. When several API processes run behind a reverse proxy, also enforce limits at the
proxy (see docs/security_guide.md). Keys combine the limit name with a client identifier (user id, IP address
or login e-mail). Memory is bounded: at most ``max_keys`` keys are tracked, least recently used first out.
"""

from __future__ import annotations

import hashlib
import math
import threading
import time
from collections import OrderedDict, deque

_MAX_KEY_LENGTH = 128
_PRUNE_EVERY = 1000


class SlidingWindowLimiter:
    def __init__(self, max_keys: int = 50_000) -> None:
        self._events: OrderedDict[str, tuple[int, deque[float]]] = OrderedDict()
        self._lock = threading.Lock()
        self._max_keys = max_keys
        self._calls = 0

    @staticmethod
    def _normalize(key: str) -> str:
        if len(key) <= _MAX_KEY_LENGTH:
            return key
        return hashlib.sha256(key.encode("utf-8", "surrogatepass")).hexdigest()

    def hit(self, key: str, limit: int, window_seconds: int) -> int | None:
        """Record a hit. Returns ``None`` if allowed, otherwise the seconds to wait."""
        key = self._normalize(key)
        now = time.monotonic()
        with self._lock:
            entry = self._events.get(key)
            if entry is None:
                entry = (window_seconds, deque())
                self._events[key] = entry
            else:
                self._events.move_to_end(key)
            events = entry[1]
            cutoff = now - window_seconds
            while events and events[0] <= cutoff:
                events.popleft()
            if len(events) >= limit:
                return max(1, math.ceil(events[0] + window_seconds - now))
            events.append(now)
            self._calls += 1
            if self._calls % _PRUNE_EVERY == 0:
                self._prune(now)
            while len(self._events) > self._max_keys:
                self._events.popitem(last=False)
            return None

    def _prune(self, now: float) -> None:
        stale = [k for k, (window, ev) in self._events.items() if not ev or ev[-1] <= now - window]
        for key in stale:
            del self._events[key]

    def __len__(self) -> int:
        return len(self._events)

    def reset(self) -> None:
        with self._lock:
            self._events.clear()
