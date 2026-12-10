// recentChats.ts — The sidebar's "Recent chats": thread id + first message, kept on this device
// (localStorage), newest first. Conversations themselves stay on the server (GET /chat/{id}).
// Called by: hooks/useChat.ts (remember), components/layout/AppLayout.tsx (list).
// Tested in: utils/recentChats.test.ts
export interface RecentChat {
  id: string;
  title: string;
  at: string;
}

const KEY = "aim.chat.recent";
const MAX = 8;
const EVENT = "aim:recent-chats";

export function recentChats(): RecentChat[] {
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    return Array.isArray(raw) ? raw.filter((c) => c && typeof c.id === "string" && typeof c.title === "string") : [];
  } catch {
    return [];
  }
}

/** Remember a conversation; a known one keeps its first title and moves to the top. */
export function rememberChat(id: string, firstMessage: string, at = new Date()): void {
  const list = recentChats();
  const known = list.find((c) => c.id === id);
  const title = (known?.title ?? firstMessage).trim().slice(0, 80) || "Conversation";
  const next = [{ id, title, at: at.toISOString() }, ...list.filter((c) => c.id !== id)].slice(0, MAX);
  localStorage.setItem(KEY, JSON.stringify(next));
  window.dispatchEvent(new Event(EVENT));
}

export function onRecentChatsChange(listener: () => void): () => void {
  window.addEventListener(EVENT, listener);
  window.addEventListener("storage", listener);
  return () => {
    window.removeEventListener(EVENT, listener);
    window.removeEventListener("storage", listener);
  };
}
