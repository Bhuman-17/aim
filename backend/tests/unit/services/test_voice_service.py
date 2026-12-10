"""services/voice_service.py + integrations/elevenlabs.py: voice is off unless enabled, tokens and speech
need accepted terms, the daily character limit holds, and the key never leaves the server.
ElevenLabs HTTP is mocked (no real calls)."""

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

import httpx
import pytest

from app.core.config import get_settings
from app.core.errors import ForbiddenError, NotFoundError, UsageLimitError
from app.core.usage_limit import DailyBudget
from app.integrations.elevenlabs import BASE_URL, ElevenLabsClient
from app.services import voice_service

USER = uuid.uuid4()


@pytest.fixture()
def voice_on(monkeypatch):
    settings = get_settings()
    for key, value in {
        "elevenlabs_enabled": True,
        "elevenlabs_api_key": "test-key",
        "elevenlabs_voice_id": "voice-1",
    }.items():
        monkeypatch.setattr(settings, key, value)
    return settings


@pytest.fixture()
def ctx(monkeypatch):
    accepted = SimpleNamespace(terms_accepted_at=datetime.now(UTC))
    monkeypatch.setattr(voice_service.user_repository, "get_user", lambda db, uid: accepted)
    return SimpleNamespace(db=None, user_id=USER)


def mocked_client(seen):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path.endswith("/single-use-token/realtime_scribe"):
            return httpx.Response(200, json={"token": "single-use"})
        return httpx.Response(200, content=b"mp3-bytes")

    http = httpx.Client(base_url=BASE_URL, transport=httpx.MockTransport(handler))
    return ElevenLabsClient(get_settings(), http)


def test_voice_is_off_unless_enabled(ctx, monkeypatch):
    monkeypatch.setattr(get_settings(), "elevenlabs_enabled", False)
    assert voice_service.status(ctx).enabled is False
    with pytest.raises(NotFoundError):
        voice_service.token(ctx)


def test_token_comes_from_the_backend_with_the_key_in_a_header(voice_on, ctx):
    seen: list[httpx.Request] = []
    assert voice_service.token(ctx, mocked_client(seen)) == "single-use"
    assert seen[0].headers["xi-api-key"] == "test-key"
    assert "test-key" not in str(seen[0].url)


def test_terms_must_be_accepted(voice_on, ctx, monkeypatch):
    monkeypatch.setattr(
        voice_service.user_repository, "get_user", lambda db, uid: SimpleNamespace(terms_accepted_at=None)
    )
    with pytest.raises(ForbiddenError):
        voice_service.token(ctx, mocked_client([]))


def test_speech_is_plain_text_and_counted_against_the_daily_limit(voice_on, ctx):
    seen: list[httpx.Request] = []
    budget = DailyBudget(per_user=40, overall=1000)
    audio = voice_service.speak(ctx, "**Done!** See https://x.org [p. 2]", mocked_client(seen), budget)
    assert audio == b"mp3-bytes"
    assert b'"text":"Done! See"' in seen[0].content
    assert budget.used(USER) == (len("Done! See"), len("Done! See"))
    assert voice_service.status(ctx, budget).chars_left_today == 40 - len("Done! See")
    with pytest.raises(UsageLimitError, match="spoken replies"):
        voice_service.speak(ctx, "x " * 30 + "end.", mocked_client(seen), budget)
    assert len(seen) == 1  # the refused reply never reached ElevenLabs
