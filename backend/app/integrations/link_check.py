"""
link_check.py — Is a web page still there? Checks search-result links before a plan shows them.

Called by: agents/curriculum_agent.py (research, through AgentDeps.links), services/chat_service.py
Calls:     httpx (HEAD, then GET when HEAD is refused)
Tested in: tests/unit/integrations/test_link_check.py (HTTP is mocked; no real calls)

A link is alive on any 2xx/3xx answer. HEAD first; 403/404/405/429/5xx get one GET (some sites refuse
HEAD only). Every link of one plan is checked in parallel, each capped at TIMEOUT_SECONDS, so the
check adds at most about that to planning. Answers are cached in this process for CACHE_SECONDS.
A site that refuses automated requests counts as dead: a plan never shows a link we could not open.
Only https links from search are checked; AIm's own template links (flights, trains) are not.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor

import httpx

TIMEOUT_SECONDS = 3.0
CACHE_SECONDS = 6 * 3600
MAX_PARALLEL = 12
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; AIm-linkcheck/1.0)"}
RETRY_WITH_GET = {403, 404, 405, 429}


class LinkChecker:
    def __init__(
        self,
        client: httpx.Client | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = client or httpx.Client(follow_redirects=True, timeout=TIMEOUT_SECONDS, headers=HEADERS)
        self._clock = clock
        self._cache: dict[str, tuple[float, bool]] = {}
        self._lock = threading.Lock()

    def alive(self, urls: Iterable[str]) -> set[str]:
        """The given links that answer with a working page (checked in parallel)."""
        unique = [u for u in dict.fromkeys(urls) if u.startswith("https://")]
        if not unique:
            return set()
        with ThreadPoolExecutor(max_workers=min(MAX_PARALLEL, len(unique))) as pool:
            answers = list(pool.map(self._alive, unique))
        return {u for u, ok in zip(unique, answers, strict=True) if ok}

    def _alive(self, url: str) -> bool:
        now = self._clock()
        with self._lock:
            hit = self._cache.get(url)
            if hit is not None and now - hit[0] < CACHE_SECONDS:
                return hit[1]
        ok = False
        try:
            response = self._client.head(url)
            if response.status_code in RETRY_WITH_GET or response.status_code >= 500:
                response = self._client.get(url)
            ok = 200 <= response.status_code < 400
        except httpx.HTTPError:
            ok = False
        with self._lock:
            self._cache[url] = (now, ok)
        return ok
