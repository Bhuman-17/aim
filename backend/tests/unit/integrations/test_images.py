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
