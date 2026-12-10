"""
images.py — One picture for a plan card: an Unsplash photo when UNSPLASH_ACCESS_KEY is set,
otherwise (or on any error) the built-in illustration for the goal's playbook.

Called by: services/plan_service.py (build_preview)
Calls:     Unsplash search API over HTTPS (httpx) when a key is set; nothing otherwise
Tested in: tests/unit/integrations/test_images.py (HTTP is mocked; no real calls)

Rules:
  * Photos carry the photographer's name and profile link (Unsplash's attribution rule), plus
    the `utm_source` parameters Unsplash asks for.
  * Results are cached per query in this process (a repeat plan for "Dubai" costs no call).
  * The key goes in the Authorization header only and is never logged.
  * Illustrations are static files in frontend/public/illustrations/<playbook>.svg. A photo also
    names its illustration (fallback_url), which the card shows if the photo fails to load.
"""

from __future__ import annotations

import logging
from collections import OrderedDict
from dataclasses import asdict, dataclass, replace
from threading import Lock

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)

UNSPLASH_SEARCH = "https://api.unsplash.com/search/photos"
UTM = "utm_source=aim&utm_medium=referral"
TIMEOUT_SECONDS = 3.0
CACHE_SIZE = 256
ILLUSTRATED = {"travel", "exam", "fitness", "project", "career", "event", "money", "habit"}


@dataclass(frozen=True)
class PlanImage:
    url: str
    alt: str
    source: str  # unsplash | illustration
    credit_name: str | None = None
    credit_url: str | None = None
    fallback_url: str | None = None  # with a photo: the illustration to show if the photo doesn't load

    def as_dict(self) -> dict[str, str | None]:
        return asdict(self)


def illustration(playbook: str | None, alt: str) -> PlanImage:
    name = playbook if playbook in ILLUSTRATED else "general"
    return PlanImage(url=f"/illustrations/{name}.svg", alt=alt, source="illustration")


class ImageFinder:
    def __init__(self, access_key: str, client: httpx.Client | None = None) -> None:
        self._key = access_key
        self._client = client
        self._cache: OrderedDict[str, PlanImage | None] = OrderedDict()
        self._lock = Lock()

    def for_plan(self, query: str, playbook: str | None) -> PlanImage:
        alt = query.strip()[:120] or "Your plan"
        photo = self._photo(query.strip().lower()) if self._key and query.strip() else None
        drawn = illustration(playbook, alt)
        return replace(photo, fallback_url=drawn.url) if photo else drawn

    def _photo(self, query: str) -> PlanImage | None:
        with self._lock:
            if query in self._cache:
                self._cache.move_to_end(query)
                return self._cache[query]
        photo = self._fetch(query)
        with self._lock:
            self._cache[query] = photo
            if len(self._cache) > CACHE_SIZE:
                self._cache.popitem(last=False)
        return photo

    def _fetch(self, query: str) -> PlanImage | None:
        params: dict[str, str | int] = {"query": query, "per_page": 1, "orientation": "landscape"}
        headers = {"Authorization": f"Client-ID {self._key}", "Accept-Version": "v1"}
        try:
            if self._client is not None:
                response = self._client.get(UNSPLASH_SEARCH, params=params, headers=headers)
            else:
                with httpx.Client(timeout=TIMEOUT_SECONDS) as client:
                    response = client.get(UNSPLASH_SEARCH, params=params, headers=headers)
            response.raise_for_status()
            results = response.json().get("results") or []
        except (httpx.HTTPError, ValueError) as error:
            logger.warning("Unsplash search failed (%s)", type(error).__name__)
            return None
        if not results:
            return None
        photo = results[0]
        user = photo.get("user") or {}
        url = (photo.get("urls") or {}).get("regular")
        if not url:
            return None
        profile = (user.get("links") or {}).get("html")
        return PlanImage(
            url=url,
            alt=(photo.get("alt_description") or query)[:120],
            source="unsplash",
            credit_name=user.get("name") or "Unsplash photographer",
            credit_url=f"{profile}?{UTM}" if profile else f"https://unsplash.com/?{UTM}",
        )


_finder: ImageFinder | None = None


def get_image_finder() -> ImageFinder:
    global _finder
    if _finder is None:
        _finder = ImageFinder(get_settings().unsplash_access_key)
    return _finder
