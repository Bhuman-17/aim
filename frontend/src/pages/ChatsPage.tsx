// ChatsPage.tsx — All past chats (GET /chats): search titles and messages, open one with its whole history,
// rename it (AIm then never changes the title again), or delete it (asks first; deletes the transcript and
// the conversation memory, not any goal that was booked from it).
// Called by: App.tsx (route /chats), linked from "All chats" in the sidebar.  Calls: api/chatApi.ts,
// hooks/usePilotData.ts (useChats).  Tested in: pages/ChatsPage.test.tsx.
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router";
import { chatApi } from "../api/chatApi";
import { useChats } from "../hooks/usePilotData";
import type { ChatSummary } from "../types/api";
import { formatDay } from "../utils/time";

export function ChatsPage() {
  const [typed, setTyped] = useState("");
  const [query, setQuery] = useState("");
  useEffect(() => {
    const t = setTimeout(() => setQuery(typed), 250);
    return () => clearTimeout(t);
  }, [typed]);
  const chats = useChats(query);

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">Chats</h1>
        <Link to={`/plans/new?new=${Date.now()}`} className="inline-flex min-h-11 items-center rounded-full bg-accent px-4 text-sm font-medium text-white no-underline">
          New chat
        </Link>
      </header>
      <label className="flex flex-col gap-1">
        <span className="sr-only">Search chats</span>
        <input
          type="search"
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
          placeholder="Search chats"
          maxLength={100}
          className="min-h-11 rounded-xl border border-border bg-surface px-3"
        />
      </label>
      {chats.isPending && <p role="status" className="text-muted">Loading your chats…</p>}
      {chats.isError && <p role="alert" className="text-care-ink">Your chats couldn't be loaded. Please refresh.</p>}
      {chats.data && chats.data.length === 0 && (
        <div className="rounded-2xl border border-border bg-surface p-5 text-center">
          <p className="font-medium">{query ? "No chats match that search." : "No chats yet."}</p>
          {!query && (
            <p className="mt-1 text-sm text-muted">
              Tell AIm a goal and your conversation will be kept here. <Link to="/plans/new">Start one</Link>
            </p>
          )}
        </div>
      )}
      {chats.data && chats.data.length > 0 && (
        <ul className="flex flex-col divide-y divide-border rounded-2xl border border-border bg-surface">
          {chats.data.map((chat) => (
            <ChatRow key={chat.thread_id} chat={chat} />
          ))}
        </ul>
      )}
    </div>
  );
}

function ChatRow({ chat }: { chat: ChatSummary }) {
  const client = useQueryClient();
  const [renaming, setRenaming] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [title, setTitle] = useState(chat.title);
  const refresh = () => client.invalidateQueries({ queryKey: ["chats"] });
  const rename = useMutation({ mutationFn: (t: string) => chatApi.rename(chat.thread_id, t), onSuccess: () => (setRenaming(false), refresh()) });
  const remove = useMutation({ mutationFn: () => chatApi.remove(chat.thread_id), onSuccess: refresh });

  const save = (e: FormEvent) => {
    e.preventDefault();
    if (title.trim()) rename.mutate(title.trim());
  };

  return (
    <li className="flex flex-col gap-2 p-3 sm:p-4">
      {renaming ? (
        <form onSubmit={save} className="flex flex-col gap-2 sm:flex-row">
          <label className="sr-only" htmlFor={`title-${chat.thread_id}`}>
            New title
          </label>
          <input
            id={`title-${chat.thread_id}`}
            autoFocus
            value={title}
            maxLength={80}
            onChange={(e) => setTitle(e.target.value)}
            onKeyDown={(e) => e.key === "Escape" && setRenaming(false)}
            className="min-h-11 flex-1 rounded-xl border border-border px-3"
          />
          <span className="flex gap-2">
            <button type="submit" disabled={rename.isPending || !title.trim()} className="min-h-11 rounded-xl bg-accent px-4 text-sm font-medium text-white disabled:opacity-50">
              Save
            </button>
            <button type="button" onClick={() => (setRenaming(false), setTitle(chat.title))} className="min-h-11 rounded-xl border border-border px-4 text-sm">
              Cancel
            </button>
          </span>
        </form>
      ) : (
        <div className="flex flex-wrap items-center gap-2">
          <Link to={`/plans/new?thread=${encodeURIComponent(chat.thread_id)}`} className="flex min-h-11 min-w-0 flex-1 flex-col justify-center no-underline">
            <span className="truncate font-medium text-ink">{chat.title}</span>
            <span className="text-xs text-muted">{formatDay(chat.updated_at)}</span>
          </Link>
          <span className="flex gap-1">
            <button type="button" onClick={() => setRenaming(true)} className="min-h-11 rounded-xl border border-border px-3 text-sm" aria-label={`Rename ${chat.title}`}>
              Rename
            </button>
            <button type="button" onClick={() => setConfirming(true)} className="min-h-11 rounded-xl border border-border px-3 text-sm text-care-ink" aria-label={`Delete ${chat.title}`}>
              Delete
            </button>
          </span>
        </div>
      )}
      {confirming && (
        <div role="alertdialog" aria-label="Delete this chat?" className="flex flex-col gap-2 rounded-xl bg-care p-3 text-sm text-care-ink sm:flex-row sm:items-center">
          <span className="flex-1">Delete this chat? Its messages go; a plan you booked from it stays in Goals.</span>
          <span className="flex gap-2">
            <button type="button" disabled={remove.isPending} onClick={() => remove.mutate()} className="min-h-11 rounded-xl bg-care-ink px-4 font-medium text-white disabled:opacity-50">
              Delete
            </button>
            <button type="button" onClick={() => setConfirming(false)} className="min-h-11 rounded-xl border border-care-ink px-4">
              Keep
            </button>
          </span>
        </div>
      )}
      {(rename.isError || remove.isError) && <p role="alert" className="text-sm text-care-ink">That didn't work. Please try again.</p>}
    </li>
  );
}
