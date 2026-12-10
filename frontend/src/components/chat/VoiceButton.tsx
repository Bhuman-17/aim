// VoiceButton.tsx — The "Talk to AIm" microphone next to Send. Hidden unless the backend says voice is
// on (ELEVENLABS_ENABLED). While on, what the user says goes to `onSaid` (sent as a chat message) and
// AIm's replies are spoken (when a voice is set up and today's spoken characters aren't used up).
// Called by: pages/ChatPage.tsx.  Calls: api/voiceApi.ts, components/chat/VoiceControls.tsx (lazy).
// Tested in: components/chat/VoiceButton.test.tsx.
import { useQuery } from "@tanstack/react-query";
import { lazy, Suspense } from "react";
import { voiceApi } from "../../api/voiceApi";

// The ElevenLabs SDK loads only when voice is on (its own chunk, not in the main bundle).
const VoiceControls = lazy(() => import("./VoiceControls").then((m) => ({ default: m.VoiceControls })));

export interface SpokenReply {
  id: string | number;
  text: string;
}

export interface VoiceProps {
  onSaid: (text: string) => void;
  reply: SpokenReply | null; // the newest thing AIm said
  disabled?: boolean;
}

export function VoiceButton(props: VoiceProps) {
  const status = useQuery({ queryKey: ["voice-status"], queryFn: voiceApi.status, staleTime: 5 * 60_000, retry: false });
  if (!status.data?.enabled) return null;
  return (
    <Suspense fallback={null}>
      <VoiceControls {...props} status={status.data} />
    </Suspense>
  );
}
