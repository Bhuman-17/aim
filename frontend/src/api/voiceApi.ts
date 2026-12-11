// voiceApi.ts — "Talk to AIm": is voice on, a single-use listening token, and a reply as audio.
// The ElevenLabs key never reaches the browser; the backend mints every token (routes/voice_routes.py).
// Called by: hooks/useVoice.ts, components/chat/VoiceButton.tsx.  Tested in: components/chat/VoiceButton.test.tsx.
import { apiDownload, apiRequest } from "./apiClient";

export interface VoiceStatus {
  enabled: boolean;
  can_speak: boolean;
  auto_speak: boolean;
  stt_model: string;
  chars_left_today: number;
}

export const voiceApi = {
  status: () => apiRequest<VoiceStatus>("/voice/status"),
  token: () => apiRequest<{ token: string }>("/voice/token", { method: "POST" }),
  speak: (text: string) => apiDownload("/voice/speak", { method: "POST", body: JSON.stringify({ text }) }),
};
