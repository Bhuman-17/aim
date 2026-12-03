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
