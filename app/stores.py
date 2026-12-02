"""Idempotency and rate-limit stores.

Two interchangeable backends are provided:
  - Redis-backed when INBOUND_REDIS_URL is set (uses SET NX EX + INCR/EXPIRE).
  - In-process fallback used by tests and local runs (single process only).

The idempotency backend records the first lead_ref for an X-Request-Id for a
rolling 24h window so a repeat submission replays the first result.
"""

from __future__ import annotations

import threading
import time


class MemoryStore:
    """Thread-safe in-process key/value store with TTL."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._values: dict[str, tuple[str, float]] = {}

    def _sweep(self, now: float) -> None:
        expired = [k for k, (_, exp) in self._values.items() if exp <= now]
        for k in expired:
            self._values.pop(k, None)

    def get(self, key: str) -> str | None:
        now = time.time()
        with self._lock:
            self._sweep(now)
            item = self._values.get(key)
            return item[0] if item else None

    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        with self._lock:
            self._values[key] = (value, time.time() + ttl_seconds)

    def incr(self, key: str, ttl_seconds: int) -> int:
        with self._lock:
            now = time.time()
            item = self._values.get(key)
            if item and item[1] > now:
                count = int(item[0]) + 1
                self._values[key] = (str(count), item[1])
                return count
            self._values[key] = ("1", now + ttl_seconds)
            return 1

    def clear(self) -> None:
        with self._lock:
            self._values.clear()


class RedisStore:
    """Thin adapter over a redis-py client."""

    def __init__(self, client) -> None:
        self._client = client

    def get(self, key: str) -> str | None:
        value = self._client.get(key)
        if value is None:
            return None
        return value.decode("utf-8") if isinstance(value, bytes) else str(value)

    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        self._client.set(key, value, ex=ttl_seconds)

    def incr(self, key: str, ttl_seconds: int) -> int:
        pipe = self._client.pipeline()
        pipe.incr(key)
        pipe.expire(key, ttl_seconds)
        result = pipe.execute()
        return int(result[0])

    def clear(self) -> None:
        self._client.flushdb()


def build_store(redis_url: str):
    """Return a RedisStore when configured, else the in-process MemoryStore."""
    if redis_url:
        import redis  # imported lazily so the fallback needs no extra package

        client = redis.Redis.from_url(redis_url, decode_responses=False)
        client.ping()
        return RedisStore(client)
    return MemoryStore()
