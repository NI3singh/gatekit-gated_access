"""Security helpers: signed session cookies, a short-lived OAuth ``state``
store (CSRF protection), and a simple fixed-window rate limiter for /redeem."""
from __future__ import annotations

import time
from collections import defaultdict, deque
from typing import Deque, Dict

from itsdangerous import BadSignature, URLSafeTimedSerializer

COOKIE_NAME = "gated_access_session"
_STATE_TTL = 600  # 10 minutes


class SessionCookie:
    """Tamper-proof session cookie carrying only the session id."""

    def __init__(self, secret: str):
        self._serializer = URLSafeTimedSerializer(secret, salt="gated-access-session")

    def sign(self, session_id: str) -> str:
        return self._serializer.dumps(session_id)

    def unsign(self, value: str, max_age: int = 86400) -> str | None:
        try:
            return self._serializer.loads(value, max_age=max_age)
        except BadSignature:
            return None


class StateStore:
    """Issues and consumes one-time OAuth ``state`` values."""

    def __init__(self) -> None:
        self._states: Dict[str, float] = {}

    def issue(self, state: str) -> None:
        self._states[state] = time.time() + _STATE_TTL
        self._gc()

    def consume(self, state: str) -> bool:
        expiry = self._states.pop(state, None)
        return expiry is not None and expiry > time.time()

    def _gc(self) -> None:
        now = time.time()
        for key in [k for k, v in self._states.items() if v < now]:
            self._states.pop(key, None)


class RateLimiter:
    """Fixed-window limiter: at most ``max_hits`` per ``window`` seconds/key."""

    def __init__(self, max_hits: int, window: int):
        self.max_hits = max_hits
        self.window = window
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.time()
        bucket = self._hits[key]
        while bucket and bucket[0] < now - self.window:
            bucket.popleft()
        if len(bucket) >= self.max_hits:
            return False
        bucket.append(now)
        return True
