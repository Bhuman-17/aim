"""
test_images.py — Unsplash photo with credit when a key is set; the playbook illustration otherwise.

Called by: pytest
Calls:     app/integrations/images.py (HTTP mocked with httpx.MockTransport)
Tested in: (this file)
"""

from __future__ import annotations

import httpx

from app.integrations.images import ImageFinder

PHOTO = {
    "results": [
        {
            "urls": {"regular": "https://images.unsplash.com/photo-1"},
            "alt_description": "Dubai skyline",
            "user": {"name": "A. Photographer", "links": {"html": "https://unsplash.com/@a"}},
        }
    ]
}


def _client(payload: dict, calls: list[httpx.Request], status: int = 200) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(status, json=payload)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_without_a_key_uses_the_illustration_and_makes_no_call() -> None:
    calls: list[httpx.Request] = []
    image = ImageFinder("", _client(PHOTO, calls)).for_plan("Dubai", "travel")
    assert image.source == "illustration" and image.url == "/illustrations/travel.svg"
    assert calls == []


def test_unknown_playbook_gets_the_general_illustration() -> None:
    assert ImageFinder("").for_plan("x", None).url == "/illustrations/general.svg"


def test_photo_has_credit_and_is_cached_per_query() -> None:
    calls: list[httpx.Request] = []
    finder = ImageFinder("key", _client(PHOTO, calls))
    first = finder.for_plan("Dubai", "travel")
    second = finder.for_plan("dubai ", "travel")
    assert first.source == "unsplash" and first.credit_name == "A. Photographer"
    assert first.credit_url and "utm_source=aim" in first.credit_url
    assert second == first and len(calls) == 1
    assert calls[0].headers["Authorization"] == "Client-ID key"
    assert first.fallback_url == "/illustrations/travel.svg"  # shown if the photo doesn't load


def test_errors_fall_back_to_the_illustration() -> None:
    calls: list[httpx.Request] = []
    image = ImageFinder("key", _client({}, calls, status=500)).for_plan("Goa", "travel")
    assert image.source == "illustration"


class _Store:
    def __init__(self) -> None:
        self.rows: dict[str, dict | None] = {}

    def get(self, key: str) -> tuple[bool, dict | None]:
        return (key in self.rows, self.rows.get(key))

    def put(self, key: str, photo: dict | None) -> None:
        self.rows[key] = photo


def test_safe_search_is_on_and_answers_go_to_the_shared_store_without_the_words() -> None:
    calls: list[httpx.Request] = []
    store = _Store()
    ImageFinder("key", _client(PHOTO, calls)).for_plan("Dubai Family Trip", "travel", store)
    assert calls[0].url.params["content_filter"] == "high"
    [key] = store.rows
    assert len(key) == 64 and "dubai" not in key  # a hash, not the user's words
    again = ImageFinder("key", _client(PHOTO, calls)).for_plan("dubai family trip", "travel", store)
    assert again.source == "unsplash" and len(calls) == 1  # a new process: served from the store


def test_the_hourly_cap_falls_back_to_the_illustration_and_errors_are_not_cached() -> None:
    calls: list[httpx.Request] = []
    now = [0.0]
    finder = ImageFinder("key", _client(PHOTO, calls), per_hour=2, clock=lambda: now[0])
    assert finder.for_plan("a", "travel").source == "unsplash"
    assert finder.for_plan("b", "travel").source == "unsplash"
    assert finder.for_plan("c", "travel").source == "illustration"  # third search this hour
    assert len(calls) == 2
    now[0] = 3600.0
    assert finder.for_plan("c", "travel").source == "unsplash"  # the next hour
    failing = ImageFinder("key", _client({}, calls, status=429))
    store = _Store()
    assert failing.for_plan("d", "travel", store).source == "illustration"
    assert store.rows == {}  # a rate-limit answer is not "no photo"
