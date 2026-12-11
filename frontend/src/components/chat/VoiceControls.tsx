// VoiceControls.tsx — The microphone button itself, loaded only when voice is on (see VoiceButton.tsx):
// listening on/off, the live words, speaking AIm's newest reply, and voice errors in plain words.
// Called by: components/chat/VoiceButton.tsx (lazy).  Calls: hooks/useVoice.ts.
// Tested in: components/chat/VoiceButton.test.tsx.
import { useEffect, useRef } from "react";
import type { VoiceStatus } from "../../api/voiceApi";
import { useVoice } from "../../hooks/useVoice";
import type { SpokenReply, VoiceProps } from "./VoiceButton";

export function VoiceControls({ onSaid, reply, disabled, status }: VoiceProps & { status: VoiceStatus }) {
  const voice = useVoice({ sttModel: status.stt_model, onSaid });
  const lastSpoken = useRef<SpokenReply["id"] | null>(reply?.id ?? null);

  useEffect(() => {
    if (!reply || reply.id === lastSpoken.current) return;
    lastSpoken.current = reply.id;
    if (status.can_speak && (voice.listening || status.auto_speak)) void voice.speak(reply.text);
  }, [reply, status, voice]);

  return (
    <div className="flex items-center gap-2">
      <button
        type="button"
        onClick={() => (voice.listening ? voice.stop() : void voice.start())}
        disabled={disabled && !voice.listening}
        aria-pressed={voice.listening}
        aria-label={voice.listening ? "Stop talking to AIm" : "Talk to AIm"}
        title={voice.listening ? "Stop talking to AIm" : "Talk to AIm"}
        className={`flex min-h-11 min-w-11 items-center justify-center rounded-xl border px-3 disabled:opacity-50 ${
          voice.listening ? "border-accent bg-accent text-white" : "border-border bg-surface text-accent-ink hover:border-accent"
        }`}
      >
        <svg aria-hidden="true" viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2">
          <rect x="9" y="3" width="6" height="11" rx="3" />
          <path d="M5 11a7 7 0 0 0 14 0M12 18v3" strokeLinecap="round" />
        </svg>
      </button>
      <span role="status" className="sr-only">
        {voice.listening ? (voice.speaking ? "AIm is speaking" : "Listening") : ""}
      </span>
      {voice.listening && voice.partial && <span className="max-w-40 truncate text-xs text-muted">{voice.partial}</span>}
      {voice.error && (
        <span role="alert" className="text-xs text-care-ink">
          {voice.error}
        </span>
      )}
    </div>
  );
}
