"""
web_search.py — Finds real web pages a plan's steps can cite (Tavily first, Exa as fallback).

Called by: agents/graph.py (the "research" step, through AgentDeps.search), services/chat_service.py
Calls:     Tavily and Exa search APIs over HTTPS (httpx), core/rate_limit.py,
           integrations/shared_limits.py + integrations/search_cache.py (when Redis is set)
Tested in: tests/unit/integrations/test_web_search.py (HTTP is mocked; no real calls)

Rules:
  * API keys go in request headers only and are never logged.
  * Respects OPEN_WEB_SEARCHES_PER_MINUTE (searches) and PROVIDER_REQUESTS_PER_MINUTE (HTTP calls).
    When the limit is reached, search returns nothing and the plan is built without sources
    (the Critic then flags the steps) instead of making the user wait. With Redis, the limits are
    shared by every server process; without it (or while it's down) they are per process.
  * With Redis, results are cached for 24 h (search_cache.py): a repeat question costs no search
    and uses no per-minute slot.
  * Any provider error falls through to the next provider, then to "no results": a search
    problem never breaks planning.
  * MCP transport (MCP_ENABLED) is not wired yet; the direct APIs are used either way
    (see docs/QA_STATUS.md, Known issues).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from app.integrations.redis_store import RedisStore, get_redis_store
from app.integrations.search_cache import RedisSearchCache, SearchCache
from app.integrations.shared_limits import build_rate_limiter

logger = logging.getLogger(__name__)

TAVILY_URL = "https://api.tavily.com/search"
EXA_URL = "https://api.exa.ai/search"
SNIPPET_CHARS = 300
TIMEOUT_SECONDS = 15.0


@dataclass(frozen=True)
class SearchResult:
    title: str
    url: str
    snippet: str


class WebSearch(Protocol):
    def search(
        self, query: str, max_results: int = 6, domains: tuple[str, ...] = ()
    ) -> list[SearchResult]: ...


class NoWebSearch:
    """Used when no search key is configured."""

    def search(self, query: str, max_results: int = 6, domains: tuple[str, ...] = ()) -> list[SearchResult]:
        return []


class TavilyExaSearch:
    def __init__(
        self,
        settings: Any,
        client: httpx.Client | None = None,
        store: RedisStore | None = None,
    ) -> None:
        self._settings = settings
        self._client = client or httpx.Client(timeout=TIMEOUT_SECONDS)
        self._searches = build_rate_limiter(store, "web-search", settings.open_web_searches_per_minute)
        self._requests = build_rate_limiter(store, "web-provider", settings.provider_requests_per_minute)
        self._cache: SearchCache | None = RedisSearchCache(store) if store is not None else None

    def search(self, query: str, max_results: int = 6, domains: tuple[str, ...] = ()) -> list[SearchResult]:
        """`domains`: only results on these domains (and their subdomains), e.g. government sites."""
        cache_key = f"{query} |domains: {','.join(domains)}" if domains else query
        if self._cache is not None:
            cached = self._cache.get(cache_key, max_results)
            if cached is not None:
                return [SearchResult(i["title"], i["url"], i["snippet"]) for i in cached][:max_results]
        results = self._search(query, max_results, domains)
        if self._cache is not None and results:
            self._cache.put(
                cache_key,
                max_results,
                [{"title": r.title, "url": r.url, "snippet": r.snippet} for r in results],
            )
        return results

    def _search(self, query: str, max_results: int, domains: tuple[str, ...] = ()) -> list[SearchResult]:
        if not self._searches.try_acquire():
            logger.warning("Web search skipped: per-minute limit reached")
            return []
        providers = []
        if self._settings.tavily_enabled and self._settings.tavily_api_key:
            providers.append(("tavily", self._tavily))
        if self._settings.exa_enabled and self._settings.exa_api_key:
            providers.append(("exa", self._exa))
        for name, provider in providers:
            if not self._requests.try_acquire():
                logger.warning("Web search skipped: provider request limit reached")
                return []
            try:
                results = provider(query, max_results, domains)
            except (httpx.HTTPError, KeyError, TypeError, ValueError) as error:
                logger.warning("Web search via %s failed: %s", name, type(error).__name__)
                continue
            if results:
                return results[:max_results]
        return []

    def _tavily(self, query: str, max_results: int, domains: tuple[str, ...] = ()) -> list[SearchResult]:
        body: dict[str, Any] = {"query": query, "max_results": max_results, "search_depth": "basic"}
        if domains:
            body["include_domains"] = list(domains)
        response = self._client.post(
            TAVILY_URL,
            headers={"Authorization": f"Bearer {self._settings.tavily_api_key}"},
            json=body,
        )
        response.raise_for_status()
        return [
            SearchResult(item["title"], item["url"], (item.get("content") or "")[:SNIPPET_CHARS])
            for item in response.json().get("results", [])
            if item.get("url", "").startswith("https://")
        ]

    def _exa(self, query: str, max_results: int, domains: tuple[str, ...] = ()) -> list[SearchResult]:
        body: dict[str, Any] = {
            "query": query,
            "numResults": max_results,
            "contents": {"text": {"maxCharacters": SNIPPET_CHARS}},
        }
        if domains:
            body["includeDomains"] = list(domains)
        response = self._client.post(EXA_URL, headers={"x-api-key": self._settings.exa_api_key}, json=body)
        response.raise_for_status()
        return [
            SearchResult(
                item.get("title") or item["url"], item["url"], (item.get("text") or "")[:SNIPPET_CHARS]
            )
            for item in response.json().get("results", [])
            if item.get("url", "").startswith("https://")
        ]


def build_web_search(settings: Any) -> WebSearch:
    if settings.web_search_ready:
        return TavilyExaSearch(settings, store=get_redis_store())
    return NoWebSearch()
