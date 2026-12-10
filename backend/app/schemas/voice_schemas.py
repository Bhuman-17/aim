"""
voice_schemas.py — Request and response shapes for "Talk to AIm" (routes/voice_routes.py).

Called by: api/routes/voice_routes.py, services/voice_service.py
Calls:     pydantic
Tested in: tests/unit/services/test_voice_service.py
"""

from pydantic import BaseModel, Field


class VoiceStatusOut(BaseModel):
    enabled: bool  # the button shows only when true
    can_speak: bool  # a voice is set up (else AIm listens but answers in text)
    auto_speak: bool
    stt_model: str
    chars_left_today: int  # spoken characters this user has left today


class VoiceTokenOut(BaseModel):
    token: str  # single-use: one listening session, minted by AIm's backend only


class SpeakIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
