"""
link_check.py — Is a web page still there? Checks search-result links before a plan shows them.

Called by: agents/curriculum_agent.py (research, through AgentDeps.links), services/chat_service.py
Calls:     httpx (HEAD, then GET when HEAD is refused)
Tested in: tests/unit/integrations/test_link_check.py (HTTP is mocked; no real calls)

A link is alive on any 2xx/3xx answer. HEAD first; 403/404/405/429/5xx get one GET (headers only;
some sites refuse HEAD only). Every link of one plan is checked in parallel and the whole check stops
at DEADLINE_SECONDS (a link still waiting then counts as dead, and is not cached), so it never adds
more than that to planning. Answers are cached in this process for CACHE_SECONDS.
A site that refuses automated requests counts as dead: a plan never shows a link we could not open,
EXCEPT the known official sites in BOT_BLOCKING_OFFICIAL (IRCTC, BLS, VFS, government visa and
passport sites): they answer bots with 403/429 but open in a browser, so 403/429 counts as alive there.
Only https links from search are checked; AIm's own template links (flights, trains) are not.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor, wait
from urllib.parse import urlsplit

import httpx

TIMEOUT_SECONDS = 3.0
DEADLINE_SECONDS = 4.0
CACHE_SECONDS = 6 * 3600
MAX_PARALLEL = 12
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; AIm-linkcheck/1.0)"}
RETRY_WITH_GET = {403, 404, 405, 429}
BOT_BLOCKED = {403, 429}
# Official sites that refuse automated requests but work in a browser (exact host or any subdomain).
BOT_BLOCKING_OFFICIAL = (
    "irctc.co.in",
    "blsinternational.com",
    "blsspainvisa.com",
    "vfsglobal.com",
    "gov.in",
    "nic.in",
    "gov.ae",
    "u.ae",
    "gov.uk",
    "gov.sg",
    "gov.au",
    "state.gov",
    "usa.gov",
    "canada.ca",
    "europa.eu",
)


def bot_blocking_official(url: str) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in BOT_BLOCKING_OFFICIAL)


def status_alive(url: str, status: int) -> bool:
    return 200 <= status < 400 or (status in BOT_BLOCKED and bot_blocking_official(url))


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
        pool = ThreadPoolExecutor(max_workers=min(MAX_PARALLEL, len(unique)))
        futures = {pool.submit(self._alive, u): u for u in unique}
        done, _late = wait(futures, timeout=DEADLINE_SECONDS)
        pool.shutdown(wait=False, cancel_futures=True)  # late links count as dead; their threads end alone
        return {futures[f] for f in done if not f.exception() and f.result()}

    def _alive(self, url: str) -> bool:
        now = self._clock()
        with self._lock:
            hit = self._cache.get(url)
            if hit is not None and now - hit[0] < CACHE_SECONDS:
                return hit[1]
        ok = False
        try:
            status = self._client.head(url).status_code
            if status in RETRY_WITH_GET or status >= 500:
                with self._client.stream("GET", url) as response:  # headers only, never the whole page
                    status = response.status_code
            ok = status_alive(url, status)
        except httpx.HTTPError:
            ok = False
        with self._lock:
            self._cache[url] = (now, ok)
        return ok
