"""
elevenlabs.py — The only place that talks to ElevenLabs. The API key stays here, on the server: the
browser only ever gets a single-use Scribe token (to transcribe the microphone), a short-lived signed
agent URL, or finished audio.

  scribe_token()       POST /v1/single-use-token/realtime_scribe  -> one token, one listening session
  signed_agent_url()   GET  /v1/convai/conversation/get-signed-url -> only when ELEVENLABS_AGENT_ID is set
  synthesize(text)     POST /v1/text-to-speech/{voice_id}          -> audio bytes (mp3)

Called by: services/voice_service.py
Calls:     httpx
Tested in: tests/unit/services/test_voice_service.py (HTTP mocked; no real calls)

Ported from FinDoc's ElevenLabsService (read-only copy), made synchronous like AIm's other clients.
"""

from __future__ import annotations

from typing import Any

import httpx

BASE_URL = "https://api.elevenlabs.io/v1"


class VoiceProviderError(RuntimeError):
    """ElevenLabs refused or failed; the message never contains the key or the user's text."""


class ElevenLabsClient:
    def __init__(self, settings: Any, client: httpx.Client | None = None) -> None:
        self._settings = settings
        self._client = client or httpx.Client(base_url=BASE_URL, timeout=20, follow_redirects=True)

    def _headers(self) -> dict[str, str]:
        return {"xi-api-key": self._settings.elevenlabs_api_key}

    def _check(self, response: httpx.Response, what: str) -> httpx.Response:
        if response.status_code >= 400:
            raise VoiceProviderError(f"ElevenLabs {what} failed ({response.status_code})")
        return response

    def scribe_token(self) -> str:
        r = self._check(
            self._client.post("/single-use-token/realtime_scribe", headers=self._headers()), "token"
        )
        token = str(r.json().get("token") or "")
        if not token:
            raise VoiceProviderError("ElevenLabs returned no token")
        return token

    def signed_agent_url(self) -> str:
        r = self._check(
            self._client.get(
                "/convai/conversation/get-signed-url",
                params={"agent_id": self._settings.elevenlabs_agent_id},
                headers=self._headers(),
            ),
            "signed URL",
        )
        url = str(r.json().get("signed_url") or "")
        if not url:
            raise VoiceProviderError("ElevenLabs returned no signed URL")
        return url

    def synthesize(self, text: str) -> bytes:
        r = self._check(
            self._client.post(
                f"/text-to-speech/{self._settings.elevenlabs_voice_id}",
                params={"output_format": self._settings.elevenlabs_tts_output_format},
                headers={**self._headers(), "Content-Type": "application/json"},
                json={"text": text, "model_id": self._settings.elevenlabs_tts_model},
            ),
            "speech",
        )
        return r.content
