"""
voice_routes.py — HTTP endpoints for "Talk to AIm". No business logic here.

Called by: the frontend (src/api/voiceApi.ts, hooks/useVoice.ts)
Calls:     services/voice_service.py
Tested in: tests/unit/services/test_voice_service.py

  GET  /api/v1/voice/status   is voice on (else the button is hidden), characters left today
  POST /api/v1/voice/token    a single-use Scribe token for one listening session (404 when voice is off)
  POST /api/v1/voice/speak    {"text"} -> audio/mpeg, counted against the daily limit (429 when used up)
"""

from fastapi import APIRouter, Depends, Response

from app.api.deps import get_user_context
from app.core.user_context import UserContext
from app.schemas.voice_schemas import SpeakIn, VoiceStatusOut, VoiceTokenOut
from app.services import voice_service

router = APIRouter(prefix="/voice", tags=["voice"])


@router.get("/status", response_model=VoiceStatusOut)
def status(ctx: UserContext = Depends(get_user_context)) -> VoiceStatusOut:
    return voice_service.status(ctx)


@router.post("/token", response_model=VoiceTokenOut)
def token(ctx: UserContext = Depends(get_user_context)) -> VoiceTokenOut:
    return VoiceTokenOut(token=voice_service.token(ctx))


@router.post("/speak", response_class=Response)
def speak(body: SpeakIn, ctx: UserContext = Depends(get_user_context)) -> Response:
    audio = voice_service.speak(ctx, body.text)
    return Response(content=audio, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})
