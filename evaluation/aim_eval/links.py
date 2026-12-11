"""
links.py — Checks that the links a plan shows open a working page (HEAD, then GET if HEAD is refused).

Called by: aim_eval/golden.py, aim_eval/features.py (E038)
Calls:     httpx (already installed with the OpenAI SDK)
Tested in: the evaluation runs

A link counts as working on any 2xx/3xx answer. Results are cached per URL for the run. Some sites
refuse automated requests (403/429); those count as broken, so the number is never rounded up, EXCEPT
the known official sites that block bots but open in a browser (IRCTC, BLS, VFS, government visa and
passport sites): the same list the app uses (app.integrations.link_check.BOT_BLOCKING_OFFICIAL).
"""

from __future__ import annotations

import threading

import httpx

from app.integrations.link_check import status_alive

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; aim-eval-linkcheck/1.0)"}


class LinkChecker:
    def __init__(self) -> None:
        self._cache: dict[str, int] = {}
        self._lock = threading.Lock()

    def status(self, url: str) -> int:
        with self._lock:
            if url in self._cache:
                return self._cache[url]
        code = 0
        try:
            with httpx.Client(follow_redirects=True, timeout=10, headers=HEADERS) as client:
                response = client.head(url)
                if response.status_code in (403, 404, 405, 429) or response.status_code >= 500:
                    response = client.get(url)
                code = response.status_code
        except httpx.HTTPError:
            code = 0
        with self._lock:
            self._cache[url] = code
        return code

    def broken(self, urls: list[str]) -> list[str]:
        return [u for u in dict.fromkeys(urls) if not status_alive(u, self.status(u))]

    def checked(self) -> dict[str, int]:
        with self._lock:
            return dict(self._cache)
