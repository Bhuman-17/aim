// chatApi.ts — Talks to the planning chat: POST /chat, POST /chat/{thread_id}/resume and
// GET /chat/{thread_id} (the history, shown again after a page refresh), and past chats:
// GET /chats?q=, PATCH /chats/{id} (rename), DELETE /chats/{id}.
// Called by: hooks/useChat.ts.  Calls: api/wake.ts fetchWithWakeup with apiClient's auth headers.
// The backend answers with Server-Sent Events over a POST (so not EventSource): we read the
// body as a stream and split it into events. Tested in: chatApi.test.ts (parseSseBlocks).

import type {
  ChatEvent,
  ChatHistory,
  ChatSummary,
  ResumeBody,
} from "../types/api";
import { API_URL, apiRequest, authHeaders } from "./apiClient";
import { fetchWithWakeup } from "./wake";

/** Split buffered SSE text into complete events; returns the events and the unfinished rest. */
export function parseSseBlocks(buffer: string): {
  events: ChatEvent[];
  rest: string;
} {
  const normalised = buffer.replace(/\r\n/g, "\n");
  const blocks = normalised.split("\n\n");
  const rest = blocks.pop() ?? "";
  const events: ChatEvent[] = [];
  for (const block of blocks) {
    let name = "message";
    const data: string[] = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) name = line.slice(6).trim();
      else if (line.startsWith("data:")) data.push(line.slice(5).trim());
    }
    if (data.length === 0) continue;
    try {
      events.push({
        event: name,
        data: JSON.parse(data.join("\n")),
      } as ChatEvent);
    } catch {
      events.push({
        event: "error",
        data: { message: "The reply could not be read." },
      });
    }
  }
  return { events, rest };
}

async function stream(
  path: string,
  body: unknown,
  onEvent: (e: ChatEvent) => void,
  signal?: AbortSignal,
) {
  const response = await fetchWithWakeup(`${API_URL}${path}`, {
    method: "POST",
    headers: await authHeaders(),
    body: JSON.stringify(body),
    signal,
  });
  if (!response.ok || !response.body) {
    const detail = await response.json().catch(() => ({}));
    onEvent({
      event: "error",
      data: {
        message: detail.message ?? "AIm couldn't answer. Please try again.",
      },
    });
    return;
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    const parsed = parseSseBlocks(buffer);
    buffer = parsed.rest;
    parsed.events.forEach(onEvent);
  }
  parseSseBlocks(`${buffer}\n\n`).events.forEach(onEvent);
}

export const chatApi = {
  history: (threadId: string) =>
    apiRequest<ChatHistory>(`/chat/${encodeURIComponent(threadId)}`),
  list: (query = "") =>
    apiRequest<ChatSummary[]>(
      `/chats${query.trim() ? `?q=${encodeURIComponent(query.trim())}` : ""}`,
    ),
  rename: (threadId: string, title: string) =>
    apiRequest<ChatSummary>(`/chats/${encodeURIComponent(threadId)}`, {
      method: "PATCH",
      body: JSON.stringify({ title }),
    }),
  remove: (threadId: string) =>
    apiRequest<void>(`/chats/${encodeURIComponent(threadId)}`, {
      method: "DELETE",
    }),
  /** `documentIds`: the notes (PDFs) attached in the composer; the chat may search only those.
   *  `askFiles`: asked from the Library's "Ask your files" box: answered from the files. */
  send: (
    message: string,
    threadId: string | null,
    onEvent: (e: ChatEvent) => void,
    documentIds: string[] = [],
    signal?: AbortSignal,
    askFiles = false,
  ) =>
    stream(
      "/chat",
      {
        message,
        thread_id: threadId,
        document_ids: documentIds,
        ...(askFiles ? { ask_files: true } : {}),
      },
      onEvent,
      signal,
    ),
  resume: (
    threadId: string,
    body: ResumeBody,
    onEvent: (e: ChatEvent) => void,
    signal?: AbortSignal,
  ) =>
    stream(
      `/chat/${encodeURIComponent(threadId)}/resume`,
      body,
      onEvent,
      signal,
    ),
};
