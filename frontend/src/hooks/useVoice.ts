// useVoice.ts — "Talk to AIm": listen with ElevenLabs Scribe (single-use token from AIm's backend) and
// play replies the backend speaks. AIm stays the brain: what the user says is handed to `onSaid` and
// sent as a normal chat message (Safety Gate, preview, Approve, Undo all apply).
// Ported from FinDoc's useFinVoice (read-only copy), in TypeScript, without the audio-level meter.
// Called by: components/chat/VoiceButton.tsx.  Calls: api/voiceApi.ts, @elevenlabs/react (useScribe).
// Tested in: components/chat/VoiceButton.test.tsx (the SDK and API are mocked).
import { CommitStrategy, useScribe } from "@elevenlabs/react";
import { useCallback, useEffect, useRef, useState } from "react";
import { isLimitReached } from "../api/apiClient";
import { voiceApi } from "../api/voiceApi";

interface Options {
  sttModel: string;
  onSaid: (text: string) => void;
}

export function useVoice({ sttModel, onSaid }: Options) {
  const [speaking, setSpeaking] = useState(false);
  const [error, setError] = useState("");
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const urlRef = useRef("");
  const speakingRef = useRef(false);
  speakingRef.current = speaking;
  const saidRef = useRef(onSaid);
  saidRef.current = onSaid;

  const scribe = useScribe({
    modelId: sttModel,
    commitStrategy: CommitStrategy.VAD, // a short natural pause sends what was said
    vadSilenceThresholdSecs: 0.9,
    minSpeechDurationMs: 150,
    minSilenceDurationMs: 400,
    onCommittedTranscript: (data: { text?: string }) => {
      const text = (data?.text ?? "").trim();
      if (text && !speakingRef.current) saidRef.current(text); // never answer AIm's own voice
    },
    onError: () => setError("Voice stopped working. You can keep typing."),
    onAuthError: () => setError("Voice couldn't start. Please try again."),
    onQuotaExceededError: () => setError("Voice is used up for now. You can keep typing."),
  });

  const stopSpeaking = useCallback(() => {
    audioRef.current?.pause();
    audioRef.current = null;
    if (urlRef.current) URL.revokeObjectURL(urlRef.current);
    urlRef.current = "";
    setSpeaking(false);
  }, []);

  const start = useCallback(async () => {
    setError("");
    if (scribe.isConnected) return;
    try {
      if (!navigator.mediaDevices?.getUserMedia) throw new Error("no microphone");
      const { token } = await voiceApi.token(); // minted by AIm's backend, good for one session
      await scribe.connect({ token, microphone: { echoCancellation: true, noiseSuppression: true } });
    } catch {
      setError("AIm couldn't use the microphone. Check the browser's permission, or keep typing.");
    }
  }, [scribe]);

  const stop = useCallback(() => {
    try {
      scribe.disconnect();
    } catch {
      /* already closed */
    }
    stopSpeaking();
  }, [scribe, stopSpeaking]);

  const speak = useCallback(
    async (text: string) => {
      if (!text.trim()) return;
      stopSpeaking();
      try {
        const blob = await voiceApi.speak(text);
        const url = URL.createObjectURL(blob);
        urlRef.current = url;
        const audio = new Audio(url);
        audioRef.current = audio;
        audio.onended = stopSpeaking;
        audio.onerror = stopSpeaking;
        setSpeaking(true);
        await audio.play();
      } catch (e) {
        stopSpeaking();
        setError(isLimitReached(e) ? "You've used today's spoken replies; AIm answers in text until midnight." : "");
      }
    },
    [stopSpeaking],
  );

  useEffect(() => () => stop(), []); // eslint-disable-line react-hooks/exhaustive-deps -- on unmount only

  return {
    listening: Boolean(scribe.isConnected),
    partial: scribe.partialTranscript ?? "",
    speaking,
    error,
    start,
    stop,
    speak,
  };
}
