// VoiceButton.test.tsx — Hidden when voice is off; when on, a token from AIm's backend starts listening,
// what is said goes to the chat, and AIm's new reply is spoken. The ElevenLabs SDK and API are mocked.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { voiceApi } from "../../api/voiceApi";
import { VoiceButton } from "./VoiceButton";

const scribe = vi.hoisted(() => ({
  isConnected: false,
  partialTranscript: "",
  connect: vi.fn(),
  disconnect: vi.fn(),
  options: null as null | { onCommittedTranscript: (d: { text: string }) => void },
}));

vi.mock("@elevenlabs/react", () => ({
  CommitStrategy: { VAD: "vad", MANUAL: "manual" },
  useScribe: (options: typeof scribe.options) => {
    scribe.options = options;
    return scribe;
  },
}));

const ON = { enabled: true, can_speak: true, auto_speak: false, stt_model: "scribe_v2_realtime", chars_left_today: 2000 };

beforeEach(() => {
  vi.restoreAllMocks();
  scribe.isConnected = false;
  scribe.connect.mockReset().mockImplementation(async () => {
    scribe.isConnected = true;
  });
  Object.defineProperty(navigator, "mediaDevices", { value: { getUserMedia: vi.fn() }, configurable: true });
});

function renderButton(props: Partial<Parameters<typeof VoiceButton>[0]> = {}) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const onSaid = vi.fn();
  const ui = (reply: { id: number; text: string } | null) => (
    <QueryClientProvider client={client}>
      <VoiceButton onSaid={onSaid} reply={reply} {...props} />
    </QueryClientProvider>
  );
  const view = render(ui(null));
  return { onSaid, rerender: (reply: { id: number; text: string } | null) => view.rerender(ui(reply)) };
}

test("hidden when voice is off", async () => {
  const status = vi.spyOn(voiceApi, "status").mockResolvedValue({ ...ON, enabled: false });
  renderButton();
  await waitFor(() => expect(status).toHaveBeenCalled());
  expect(screen.queryByRole("button", { name: "Talk to AIm" })).not.toBeInTheDocument();
});

test("listening uses a backend token; what is said goes to the chat; the next reply is spoken", async () => {
  vi.spyOn(voiceApi, "status").mockResolvedValue(ON);
  const token = vi.spyOn(voiceApi, "token").mockResolvedValue({ token: "single-use" });
  const speak = vi.spyOn(voiceApi, "speak").mockResolvedValue(new Blob(["mp3"]));
  URL.createObjectURL = vi.fn(() => "blob:x");
  URL.revokeObjectURL = vi.fn();
  vi.spyOn(window.HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
  vi.spyOn(window.HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
  const { onSaid, rerender } = renderButton();

  fireEvent.click(await screen.findByRole("button", { name: "Talk to AIm" }));
  await waitFor(() => expect(scribe.connect).toHaveBeenCalledWith(expect.objectContaining({ token: "single-use" })));
  expect(token).toHaveBeenCalledTimes(1);

  act(() => scribe.options?.onCommittedTranscript({ text: "clear my day" }));
  expect(onSaid).toHaveBeenCalledWith("clear my day");

  rerender({ id: 1, text: "Here's how I'd move today's sessions." });
  await waitFor(() => expect(speak).toHaveBeenCalledWith("Here's how I'd move today's sessions."));
});
