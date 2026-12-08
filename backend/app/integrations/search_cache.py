"""
search_cache.py — Keeps Tavily / Exa search results in Redis for 24 hours.

Called by: integrations/web_search.py (TavilyExaSearch)
Calls:     integrations/redis_store.py
Tested in: tests/unit/integrations/test_web_search.py (fakeredis, and a Redis that is down)

The same question within a day is answered from the cache: no paid search, no per-minute slot
used. Only non-empty results are kept (an empty answer may be a passing provider problem).
Without Redis there is no cache, exactly as before; with Redis down, a lookup is a miss and a
store is skipped (redis_store.RedisStore.run), so search still works.

Key: search:v1:<sha256 of the normalised query and the result count>. The query itself is not
stored in the key, only its hash; the value is the results' title, url and snippet as JSON.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Protocol

from app.integrations.redis_store import RedisStore

TTL_SECONDS = 24 * 3600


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
