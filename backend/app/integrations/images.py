"""
images.py — One picture for a plan card: an Unsplash photo when UNSPLASH_ACCESS_KEY is set,
otherwise (or on any error) the built-in illustration for the goal's playbook.

Called by: services/plan_service.py (build_preview)
Calls:     Unsplash search API over HTTPS (httpx) when a key is set; nothing otherwise
Tested in: tests/unit/integrations/test_images.py (HTTP is mocked; no real calls)

Rules:
  * Photos carry the photographer's name and profile link (Unsplash's attribution rule), plus
    the `utm_source` parameters Unsplash asks for. Photos are hotlinked (Unsplash's own URLs).
  * Unsplash's safe-search filter is on (content_filter=high).
  * Results are cached per query: in this process, and in the database when the caller passes a
    PhotoStore (migration 0018, shared by everyone, keyed by a hash of the words), so a repeat plan
    for "Dubai" costs no call.
  * At most UNSPLASH_REQUESTS_PER_HOUR calls an hour from this process (the demo key allows 50); past
    that, and on no result or any error, the illustration is shown (day photos are simply left out).
  * The key goes in the Authorization header only and is never logged.
  * Illustrations are static files in frontend/public/illustrations/<playbook>.svg. A photo also
    names its illustration (fallback_url), which the card shows if the photo fails to load.
"""

from __future__ import annotations

import hashlib
import logging
import time
from collections import OrderedDict, deque
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from threading import Lock
from typing import Any, Protocol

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


class PhotoStore(Protocol):
    """A shared cache of Unsplash answers. get -> (found, photo-or-None); put stores None for 'no result'."""

    def get(self, key: str) -> tuple[bool, dict[str, Any] | None]: ...
    def put(self, key: str, photo: dict[str, Any] | None) -> None: ...


def query_key(query: str) -> str:
    """The cache key: a hash of the normalised words, so the words themselves are never stored."""
    words = " ".join(query.lower().split())
    return hashlib.sha256(words.encode("utf-8")).hexdigest()


def illustration(playbook: str | None, alt: str) -> PlanImage:
    name = playbook if playbook in ILLUSTRATED else "general"
    return PlanImage(url=f"/illustrations/{name}.svg", alt=alt, source="illustration")


class ImageFinder:
    def __init__(
        self,
        access_key: str,
        client: httpx.Client | None = None,
        per_hour: int = 40,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._key = access_key
        self._client = client
        self._per_hour = per_hour
        self._clock = clock
        self._calls: deque[float] = deque()
        self._cache: OrderedDict[str, PlanImage | None] = OrderedDict()
        self._lock = Lock()

    def for_plan(self, query: str, playbook: str | None, store: PhotoStore | None = None) -> PlanImage:
        alt = query.strip()[:120] or "Your plan"
        photo = self.photo(query, store)
        drawn = illustration(playbook, alt)
        return replace(photo, fallback_url=drawn.url) if photo else drawn

    def photo(self, query: str, store: PhotoStore | None = None) -> PlanImage | None:
        """An Unsplash photo for the words, or None (no key, no result, the hourly cap, an error)."""
        words = " ".join(query.lower().split())
        if not self._key or not words:
            return None
        with self._lock:
            if words in self._cache:
                self._cache.move_to_end(words)
                return self._cache[words]
        key = query_key(words)
        if store is not None:
            found, saved = store.get(key)
            if found:
                cached = PlanImage(**saved) if saved else None
                self._remember(words, cached)
                return cached
        if not self._take_call():
            return None  # over the hourly cap: not cached, so a later plan tries again
        photo, definite = self._fetch(words)
        if definite:  # a real answer (a photo or "no result"); errors are not cached
            self._remember(words, photo)
            if store is not None:
                store.put(key, photo.as_dict() if photo else None)
        return photo

    def _remember(self, words: str, photo: PlanImage | None) -> None:
        with self._lock:
            self._cache[words] = photo
            if len(self._cache) > CACHE_SIZE:
                self._cache.popitem(last=False)

    def _take_call(self) -> bool:
        now = self._clock()
        with self._lock:
            while self._calls and now - self._calls[0] >= 3600:
                self._calls.popleft()
            if self._per_hour and len(self._calls) >= self._per_hour:
                return False
            self._calls.append(now)
            return True

    def _fetch(self, query: str) -> tuple[PlanImage | None, bool]:
        params: dict[str, str | int] = {
            "query": query,
            "per_page": 1,
            "orientation": "landscape",
            "content_filter": "high",  # Unsplash's safe search
        }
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
            return None, False
        if not results:
            return None, True
        photo = results[0]
        user = photo.get("user") or {}
        url = (photo.get("urls") or {}).get("regular")
        if not url:
            return None, True
        profile = (user.get("links") or {}).get("html")
        return PlanImage(
            url=url,
            alt=(photo.get("alt_description") or query)[:120],
            source="unsplash",
            credit_name=user.get("name") or "Unsplash photographer",
            credit_url=f"{profile}?{UTM}" if profile else f"https://unsplash.com/?{UTM}",
        ), True


_finder: ImageFinder | None = None


def get_image_finder() -> ImageFinder:
    global _finder
    if _finder is None:
        settings = get_settings()
        _finder = ImageFinder(settings.unsplash_access_key, per_hour=settings.unsplash_requests_per_hour)
    return _finder
