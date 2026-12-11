"""
voice_service.py — "Talk to AIm": the browser listens with ElevenLabs Scribe and hears replies spoken,
but AIm's own chat stays the brain. What is said is sent as a normal chat message, so it passes the
Safety Gate, and every change is still a preview with Approve and Undo.

  status(ctx)        is voice on, can AIm speak, characters left today
  token(ctx)         a single-use Scribe token (only this backend can start a listening session)
  speak(ctx, text)   the reply as audio, counted against the daily character limit

The daily limit (VOICE_CHARS_PER_USER_PER_DAY, VOICE_CHARS_PER_DAY) uses the same counters as the AI
call limit (core/usage_limit.DailyBudget; in Redis when REDIS_URL is set, under the "voice" prefix).

Called by: api/routes/voice_routes.py
Calls:     integrations/elevenlabs.py, skills/spoken_text.py, core/usage_limit.py,
           repositories/user_repository.py
Tested in: tests/unit/services/test_voice_service.py
"""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any

from app.core.config import get_settings
from app.core.errors import ForbiddenError, NotFoundError, UsageLimitError, ValidationFailedError
from app.core.usage_limit import Budget, DailyBudget
from app.core.user_context import UserContext
from app.integrations.elevenlabs import ElevenLabsClient, VoiceProviderError
from app.repositories import user_repository
from app.schemas.voice_schemas import VoiceStatusOut
from app.skills.spoken_text import spoken_text

logger = logging.getLogger(__name__)

LIMIT_MESSAGE = (
    "You've used today's spoken replies. They reset at midnight; until then AIm answers in text, "
    "and you can still talk to it."
)
UNAVAILABLE = "Voice isn't available right now. You can keep typing."


@lru_cache
def get_voice_budget() -> Budget:
    from app.integrations.redis_store import get_redis_store
    from app.integrations.shared_limits import RedisDailyBudget

    s = get_settings()
    local = DailyBudget(s.voice_chars_per_user_per_day, s.voice_chars_per_day, s.default_timezone)
    store = get_redis_store()
    return RedisDailyBudget(store, local, kind="voice") if store is not None else local


@lru_cache
def get_client() -> Any:
    return ElevenLabsClient(get_settings())


def _enabled() -> bool:
    s = get_settings()
    return bool(s.elevenlabs_enabled and s.elevenlabs_api_key)


def _require(ctx: UserContext) -> None:
    if not _enabled():
        raise NotFoundError("Voice")
    user = user_repository.get_user(ctx.db, ctx.user_id)
    if user is None or user.terms_accepted_at is None:
        raise ForbiddenError("Please read and accept how AIm works first.")


def _left(ctx: UserContext, budget: Budget) -> int:
    mine, everyone = budget.used(ctx.user_id)
    left = [limit - used for limit, used in ((budget.per_user, mine), (budget.overall, everyone)) if limit]
    return max(0, min(left)) if left else 10**6


def status(ctx: UserContext, budget: Budget | None = None) -> VoiceStatusOut:
    s = get_settings()
    on = _enabled()
    return VoiceStatusOut(
        enabled=on,
        can_speak=on and bool(s.elevenlabs_voice_id),
        auto_speak=s.elevenlabs_auto_speak,
        stt_model=s.elevenlabs_stt_model,
        chars_left_today=_left(ctx, budget or get_voice_budget()) if on else 0,
    )


def token(ctx: UserContext, client: Any = None) -> str:
    _require(ctx)
    try:
        return str((client or get_client()).scribe_token())
    except VoiceProviderError as error:
        logger.warning("Voice token failed: %s", error)
        raise ValidationFailedError(UNAVAILABLE) from error


def speak(ctx: UserContext, text: str, client: Any = None, budget: Budget | None = None) -> bytes:
    _require(ctx)
    if not get_settings().elevenlabs_voice_id:
        raise ValidationFailedError("No voice is set up, so AIm answers in text.")
    words = spoken_text(text)
    if not words:
        raise ValidationFailedError("There is nothing to say.")
    budget = budget or get_voice_budget()
    try:
        budget.charge(ctx.user_id, len(words))  # charged before the call: a failed call costs a little
    except UsageLimitError as error:
        raise UsageLimitError(LIMIT_MESSAGE) from error
    try:
        audio: bytes = (client or get_client()).synthesize(words)
    except VoiceProviderError as error:
        logger.warning("Speech failed: %s", error)
        raise ValidationFailedError(UNAVAILABLE) from error
    logger.info("Spoke %d characters", len(words))  # the count only, never the text
    return audio
