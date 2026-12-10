"""Tests for integrations/web_search.py. HTTP is mocked with httpx.MockTransport: no real calls."""

from types import SimpleNamespace

import httpx

from app.integrations.web_search import EXA_URL, TAVILY_URL, NoWebSearch, TavilyExaSearch, build_web_search


def settings(**overrides):
    values = dict(
        tavily_enabled=True,
        tavily_api_key="t-key",
        exa_enabled=True,
        exa_api_key="e-key",
        open_web_searches_per_minute=10,
        provider_requests_per_minute=60,
        web_search_ready=True,
    )
    values.update(overrides)
    return SimpleNamespace(**values)


def client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_tavily_first_and_only_https_links():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        assert request.headers["Authorization"] == "Bearer t-key"
        return httpx.Response(
            200,
            json={
                "results": [
                    {"title": "GATE syllabus", "url": "https://gate.example/syllabus", "content": "x" * 999},
                    {"title": "Plain http", "url": "http://insecure.example", "content": ""},
                ]
            },
        )

    results = TavilyExaSearch(settings(), client(handler)).search("crack GATE")
    assert seen == [TAVILY_URL]
    assert [r.url for r in results] == ["https://gate.example/syllabus"]
    assert len(results[0].snippet) == 300


def test_falls_back_to_exa_when_tavily_fails():
    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == TAVILY_URL:
            return httpx.Response(500)
        assert request.headers["x-api-key"] == "e-key"
        return httpx.Response(
            200, json={"results": [{"title": "Exa", "url": "https://exa.example", "text": "t"}]}
        )

    results = TavilyExaSearch(settings(), client(handler)).search("plan a wedding")
    assert [r.title for r in results] == ["Exa"]
    assert str(EXA_URL).startswith("https://")


def test_all_providers_failing_gives_no_results_instead_of_an_error():
    results = TavilyExaSearch(settings(), client(lambda r: httpx.Response(503))).search("x")
    assert results == []


def test_per_minute_limit_skips_search():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(200, json={"results": []})

    search = TavilyExaSearch(settings(open_web_searches_per_minute=1, exa_enabled=False), client(handler))
    search.search("first")
    assert search.search("second") == []
    assert len(calls) == 1


def test_no_keys_means_no_search():
    assert isinstance(build_web_search(settings(web_search_ready=False)), NoWebSearch)


# ---- 24-hour cache in Redis (fakeredis; no real server) ----

import fakeredis  # noqa: E402
import redis  # noqa: E402

from app.integrations.redis_store import RedisStore  # noqa: E402
from app.integrations.search_cache import TTL_SECONDS  # noqa: E402


def _tavily_counting(calls):
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(
            200,
            json={"results": [{"title": "Couch to 5K", "url": "https://nhs.example/c25k", "content": "run"}]},
        )

    return handler


def test_results_are_cached_for_a_day_and_a_hit_costs_nothing():
    server = fakeredis.FakeServer()
    calls: list[str] = []
    store = RedisStore(fakeredis.FakeRedis(server=server, decode_responses=True))
    search = TavilyExaSearch(settings(open_web_searches_per_minute=1), client(_tavily_counting(calls)), store)
    first = search.search("Run 5 km in 8 weeks")
    again = search.search("  run 5 KM in 8 weeks ")  # same question, other spacing and case
    assert first == again and first[0].url == "https://nhs.example/c25k"
    assert len(calls) == 1  # the repeat was not sent, and didn't use the 1-per-minute search slot
    keys = store.client.keys("aim:search:v1:*")
    assert len(keys) == 1 and "run" not in keys[0]  # only a hash of the question is in the key
    assert 0 < store.client.ttl(keys[0]) <= TTL_SECONDS
    other_process = TavilyExaSearch(
        settings(), client(_tavily_counting(calls)), RedisStore(fakeredis.FakeRedis(server=server))
    )
    assert other_process.search("run 5 km in 8 weeks") == first and len(calls) == 1


def test_empty_results_are_not_cached():
    store = RedisStore(fakeredis.FakeRedis(decode_responses=True))
    search = TavilyExaSearch(settings(), client(lambda r: httpx.Response(200, json={"results": []})), store)
    assert search.search("nothing") == []
    assert store.client.keys("aim:search:*") == []


class _DownRedis:
    def __getattr__(self, name):
        def fail(*args, **kwargs):
            raise redis.TimeoutError("timed out")

        return fail


def test_search_still_works_when_redis_is_down():
    calls: list[str] = []
    search = TavilyExaSearch(settings(), client(_tavily_counting(calls)), RedisStore(_DownRedis()))
    assert search.search("plan a wedding")[0].title == "Couch to 5K"
    assert search.search("plan a wedding")  # no cache, but no error either
    assert len(calls) == 2


def test_domain_filter_is_sent_to_both_providers():
    import json

    bodies = {}

    def handler(request: httpx.Request) -> httpx.Response:
        bodies[str(request.url)] = json.loads(request.content)
        if str(request.url) == TAVILY_URL:
            return httpx.Response(200, json={"results": []})
        return httpx.Response(
            200, json={"results": [{"title": "ICP", "url": "https://icp.gov.ae/", "text": ""}]}
        )

    results = TavilyExaSearch(settings(), client(handler)).search("Dubai visa", domains=("gov.ae", "u.ae"))
    assert bodies[TAVILY_URL]["include_domains"] == ["gov.ae", "u.ae"]
    assert bodies[EXA_URL]["includeDomains"] == ["gov.ae", "u.ae"]
    assert [r.url for r in results] == ["https://icp.gov.ae/"]


def test_no_domain_filter_by_default():
    import json

    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(
            200, json={"results": [{"title": "a", "url": "https://a.example", "content": ""}]}
        )

    TavilyExaSearch(settings(), client(handler)).search("Goa trip")
    assert "include_domains" not in bodies[0]


def test_without_redis_results_are_cached_in_memory():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(200, json={"results": [{"title": "T", "url": "https://a.org", "content": "c"}]})

    search = TavilyExaSearch(settings(), client(handler))
    first = search.search("GATE CSE guide", max_results=4)
    assert search.search("gate  cse GUIDE", max_results=4) == first  # same question, normalised
    assert len(calls) == 1
    search.search("GATE CSE guide", max_results=4, domains=("gov.in",))  # another filter is another search
    assert len(calls) == 2


def test_memory_cache_expires_and_drops_the_oldest():
    from app.integrations.search_cache import TTL_SECONDS, MemorySearchCache

    now = [0.0]
    cache = MemorySearchCache(clock=lambda: now[0], entries=2)
    row = [{"title": "T", "url": "https://a.org", "snippet": ""}]
    cache.put("a", 4, row)
    cache.put("b", 4, row)
    cache.put("c", 4, row)
    assert cache.get("a", 4) is None and cache.get("c", 4) == row
    now[0] = TTL_SECONDS
    assert cache.get("c", 4) is None
