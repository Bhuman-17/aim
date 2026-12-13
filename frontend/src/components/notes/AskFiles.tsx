// AskFiles.tsx — "Ask your files" on the Library page: one question about all the user's PDFs, or about one
// file ("Ask about this file" in the list). The answer comes from the chat endpoint in a new chat, so every
// question passes the Safety Gate; the reply cites "[file, p. N]" (pages from the database).
// Called by: pages/NotesPage.tsx.  Calls: api/chatApi.ts (POST /chat with ask_files, document_ids).
// Tested in: components/notes/AskFiles.test.tsx, e2e/library-ask.spec.ts.
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router";
import { chatApi } from "../../api/chatApi";
import type { ChatEvent } from "../../types/api";

export interface AskScope {
  id: string;
  title: string;
}

interface Props {
  scope: AskScope | null; // one file, or null for the whole Library
  onClearScope: () => void;
}

type Asked =
  | { status: "idle" }
  | { status: "asking" }
  | {
      status: "answered";
      text: string;
      thread: string | null;
      planning: boolean;
    }
  | { status: "error"; message: string };

export function AskFiles({ scope, onClearScope }: Props) {
  const [question, setQuestion] = useState("");
  const [asked, setAsked] = useState<Asked>({ status: "idle" });
  const input = useRef<HTMLInputElement>(null);
  const abort = useRef<AbortController | null>(null);

  useEffect(() => {
    if (scope) input.current?.focus(); // "Ask about this file" puts the cursor in the box
  }, [scope]);
  useEffect(() => () => abort.current?.abort(), []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const text = question.trim();
    if (!text || asked.status === "asking") return;
    abort.current?.abort();
    const controller = new AbortController();
    abort.current = controller;
    setAsked({ status: "asking" });
    const replies: string[] = [];
    let thread: string | null = null;
    let planning = false;
    let failed: string | null = null;
    const onEvent = (e: ChatEvent) => {
      if (e.event === "message") replies.push(e.data.text);
      else if (e.event === "questions" || e.event === "plan") planning = true;
      else if (e.event === "done") thread = e.data.thread_id;
      else if (e.event === "error") failed = e.data.message;
    };
    try {
      await chatApi.send(
        text,
        null,
        onEvent,
        scope ? [scope.id] : [],
        controller.signal,
        true,
      );
    } catch {
      if (controller.signal.aborted) return;
      failed = "AIm couldn't answer. Please try again.";
    }
    if (failed) setAsked({ status: "error", message: failed });
    else
      setAsked({
        status: "answered",
        text: replies.join("\n\n"),
        thread,
        planning,
      });
  }

  const label = scope ? `Ask about ${scope.title}` : "Ask your files";
  return (
    <section
      aria-labelledby="ask-files-heading"
      className="flex flex-col gap-3 rounded-2xl border border-border bg-surface p-4"
    >
      <div>
        <h2 id="ask-files-heading" className="font-semibold">
          Ask your files
        </h2>
        <p className="text-sm text-muted">
          AIm answers from your PDFs and names the page. What they don't cover
          is marked as general tips.
        </p>
      </div>
      {scope && (
        <p className="flex flex-wrap items-center gap-2 text-sm">
          <span className="rounded-full bg-accent-soft px-3 py-1 text-accent-ink">
            Only: {scope.title}
          </span>
          <button
            type="button"
            onClick={onClearScope}
            className="min-h-11 px-2 text-sm text-muted underline"
          >
            Ask all files
          </button>
        </p>
      )}
      <form onSubmit={submit} className="flex flex-col gap-2 sm:flex-row">
        <label htmlFor="ask-files-input" className="sr-only">
          {label}
        </label>
        <input
          id="ask-files-input"
          ref={input}
          value={question}
          maxLength={2000}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder={
            scope
              ? "What does this file say about…"
              : "How long should my warm-up be?"
          }
          className="min-h-11 min-w-0 flex-1 rounded-xl border border-border bg-surface px-3 text-base"
        />
        <button
          type="submit"
          disabled={!question.trim() || asked.status === "asking"}
          className="min-h-11 rounded-xl bg-ink px-5 text-sm font-semibold text-white disabled:opacity-60"
        >
          {asked.status === "asking" ? "Reading…" : "Ask"}
        </button>
      </form>
      <div aria-live="polite">
        {asked.status === "asking" && (
          <p role="status" className="text-sm text-muted">
            Reading your files…
          </p>
        )}
        {asked.status === "answered" && (
          <div className="flex flex-col gap-2 rounded-xl bg-accent-soft/40 px-3 py-2 text-sm">
            {asked.text && <p className="whitespace-pre-line">{asked.text}</p>}
            {asked.planning && (
              <p>That sounds like something to plan: carry on in the chat.</p>
            )}
            {asked.thread && (
              <Link
                to={`/plans/new?thread=${encodeURIComponent(asked.thread)}`}
                className="inline-flex min-h-11 items-center self-start text-accent-ink underline"
              >
                Continue in the chat
              </Link>
            )}
          </div>
        )}
      </div>
      {asked.status === "error" && (
        <p
          role="alert"
          className="rounded-xl bg-care px-3 py-2 text-sm text-care-ink"
        >
          {asked.message}
        </p>
      )}
    </section>
  );
}
