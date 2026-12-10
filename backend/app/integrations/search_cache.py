"""
search_cache.py — Keeps Tavily / Exa search results in Redis for 24 hours.

Called by: integrations/web_search.py (TavilyExaSearch)
Calls:     integrations/redis_store.py
Tested in: tests/unit/integrations/test_web_search.py (fakeredis, and a Redis that is down)

The same question within a day is answered from the cache: no paid search, no per-minute slot
used. Only non-empty results are kept (an empty answer may be a passing provider problem).
Without Redis there is no cache, exactly as before; with Redis down, a lookup is a miss and a
store is skipped (redis_store.RedisStore.run), so search still works.

Without Redis, MemorySearchCache keeps the same results in this process (24 h, at most 256 queries),
so a repeat search during one plan, an eval run or a busy hour still costs nothing.

Key: search:v1:<sha256 of the normalised query and the result count>. The query itself is not
stored in the key, only its hash; the value is the results' title, url and snippet as JSON.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from typing import Any, Protocol

from app.integrations.redis_store import RedisStore

TTL_SECONDS = 24 * 3600
MEMORY_ENTRIES = 256


class SearchCache(Protocol):
    def get(self, query: str, max_results: int) -> list[dict[str, str]] | None: ...
    def put(self, query: str, max_results: int, results: list[dict[str, str]]) -> None: ...


class RedisSearchCache:
    def __init__(self, store: RedisStore) -> None:
        self.store = store

    def _key(self, query: str, max_results: int) -> str:
        normal = " ".join(query.lower().split())
        digest = hashlib.sha256(f"{max_results}|{normal}".encode()).hexdigest()
        return self.store.key("search", "v1", digest)

    def get(self, query: str, max_results: int) -> list[dict[str, str]] | None:
        raw = self.store.run(lambda r: r.get(self._key(query, max_results)), lambda: None)
        if not raw:
            return None
        try:
            items = json.loads(raw)
        except ValueError:
            return None
        return items if isinstance(items, list) else None

    def put(self, query: str, max_results: int, results: list[dict[str, str]]) -> None:
        if not results:
            return
        payload = json.dumps(results)

        def store(r: Any) -> None:
            r.set(self._key(query, max_results), payload, ex=TTL_SECONDS)

        self.store.run(store, lambda: None)


class MemorySearchCache:
    """The same cache in this process's memory (no Redis): least recently used dropped first."""

    def __init__(self, clock: Callable[[], float] = time.monotonic, entries: int = MEMORY_ENTRIES) -> None:
        self._clock = clock
        self._entries = entries
        self._items: OrderedDict[str, tuple[float, list[dict[str, str]]]] = OrderedDict()
        self._lock = threading.Lock()

    @staticmethod
    def _key(query: str, max_results: int) -> str:
        return f"{max_results}|{' '.join(query.lower().split())}"

    def get(self, query: str, max_results: int) -> list[dict[str, str]] | None:
        key = self._key(query, max_results)
        with self._lock:
            hit = self._items.get(key)
            if hit is None:
                return None
            if self._clock() - hit[0] >= TTL_SECONDS:
                del self._items[key]
                return None
            self._items.move_to_end(key)
            return list(hit[1])

    def put(self, query: str, max_results: int, results: list[dict[str, str]]) -> None:
        if not results:
            return
        with self._lock:
            self._items[self._key(query, max_results)] = (self._clock(), list(results))
            self._items.move_to_end(self._key(query, max_results))
            while len(self._items) > self._entries:
                self._items.popitem(last=False)
