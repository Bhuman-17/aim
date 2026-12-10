"""integrations/link_check.py: dead or refused links are dropped; HTTP is mocked (no real calls)."""

import httpx

from app.integrations.link_check import CACHE_SECONDS, LinkChecker


def checker(handler, clock=lambda: 0.0):
    return LinkChecker(httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True), clock)


def test_working_pages_stay_and_dead_or_refused_ones_go():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.host))
        return {
            "ok.org": httpx.Response(200),
            "gone.org": httpx.Response(404),
            "nohead.org": httpx.Response(405 if request.method == "HEAD" else 200),
            "bot.org": httpx.Response(403),
        }[request.url.host]

    alive = checker(handler).alive(
        [
            "https://ok.org/a",
            "https://gone.org/b",
            "https://nohead.org/c",
            "https://bot.org/d",
            "http://ok.org/x",
        ]
    )
    assert alive == {"https://ok.org/a", "https://nohead.org/c"}  # plain http is never shown
    assert ("GET", "nohead.org") in seen and ("GET", "ok.org") not in seen


def test_answers_are_cached_and_errors_count_as_dead():
    calls = []
    now = [0.0]

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        raise httpx.ConnectTimeout("slow")

    links = checker(handler, clock=lambda: now[0])
    assert links.alive(["https://slow.org"]) == set()
    links.alive(["https://slow.org"])
    assert len(calls) == 1
    now[0] = CACHE_SECONDS
    links.alive(["https://slow.org"])
    assert len(calls) == 2
