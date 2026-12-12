// PlanTabs.tsx — The plan page's other tabs (design V2PlanDetail): Conversation (the chat this plan came
// from, read-only, with "Message about this plan" which carries on in that chat), Files (PDFs linked to
// this plan, add one), and Changes (plan created, edits and re-plans, newest first, with Undo).
// Called by: pages/GoalDetailPage.tsx.  Calls: api/chatApi.ts, api/pilotApi.ts (goalsApi.revisions,
// goalsApi.replans, goalsApi.actOnRevision, planChangesApi.act), hooks/useDocuments.ts,
// hooks/usePilotData.ts (useChats).  Tested in: components/plan/PlanTabs.test.tsx.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { chatApi } from "../../api/chatApi";
import { MAX_UPLOAD_MB, documentsApi } from "../../api/documentsApi";
import { goalsApi, planChangesApi } from "../../api/pilotApi";
import { useAttachDocument, useDocuments, useUploadDocument } from "../../hooks/useDocuments";
import { useChats } from "../../hooks/usePilotData";
import type { Goal } from "../../types/api";
import { formatDay, formatTime } from "../../utils/time";

const card = "rounded-2xl border border-border bg-surface p-4";
const when = (iso: string) => `${formatDay(iso)}, ${formatTime(iso)}`;

export function PlanConversation({ goal }: { goal: Goal }) {
  const chats = useChats();
  const navigate = useNavigate();
  const [draft, setDraft] = useState("");
  const chat = chats.data?.find((c) => c.goal_id === goal.id);
  const history = useQuery({
    queryKey: ["chat-history", chat?.thread_id],
    queryFn: () => chatApi.history(chat!.thread_id),
    enabled: !!chat,
  });

  const send = (e: FormEvent) => {
    e.preventDefault();
    const text = draft.trim();
    if (!text) return;
    const where = chat ? `/plans/new?thread=${encodeURIComponent(chat.thread_id)}` : `/plans/new?new=${Date.now()}`;
    navigate(where, { state: { message: chat ? text : `About my plan "${goal.title}": ${text}` } });
  };

  return (
    <section aria-label="Conversation" className={`${card} flex flex-col gap-3`}>
      {chats.isPending && <p role="status" className="text-sm text-muted">Loading the conversation…</p>}
      {chats.data && !chat && <p className="text-sm text-muted">This plan wasn't made in a chat. Send a message below to talk about it.</p>}
      {history.data && (
        <ol className="flex max-h-[28rem] flex-col gap-2 overflow-y-auto">
          {history.data.lines.map((line, i) => (
            <li
              key={i}
              className={`max-w-[85%] rounded-2xl px-3 py-2 text-sm break-words whitespace-pre-wrap ${
                line.role === "user" ? "self-end bg-accent text-white" : "self-start bg-routine text-ink"
              }`}
            >
              <span className="sr-only">{line.role === "user" ? "You: " : "AIm: "}</span>
              {line.text}
            </li>
          ))}
        </ol>
      )}
      {history.isError && <p role="alert" className="text-sm text-danger-ink">The conversation couldn't load.</p>}
      {chat && (
        <Link to={`/plans/new?thread=${encodeURIComponent(chat.thread_id)}`} className="inline-flex min-h-11 items-center self-start text-sm text-accent-ink underline">
          Open the whole chat (answers and plan cards)
        </Link>
      )}
      <form onSubmit={send} className="flex flex-col gap-2 sm:flex-row">
        <label htmlFor="plan-message" className="sr-only">
          Message about this plan
        </label>
        <input
          id="plan-message"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Message about this plan"
          className="min-h-11 flex-1 rounded-xl border border-border bg-surface px-3"
        />
        <button type="submit" disabled={!draft.trim()} className="min-h-11 rounded-xl bg-accent px-5 text-sm font-semibold text-white disabled:opacity-50">
          Send
        </button>
      </form>
    </section>
  );
}

export function PlanFiles({ goalId }: { goalId: string }) {
  const docs = useDocuments();
  const upload = useUploadDocument(goalId);
  const attach = useAttachDocument();
  const input = useRef<HTMLInputElement>(null);
  const kept = upload.data?.relevance && !upload.data.relevance.relevant && !attach.isSuccess ? upload.data : null;
  const [opening, setOpening] = useState<string | null>(null);
  const mine = (docs.data ?? []).filter((d) => d.goal_id === goalId);

  const open = async (id: string) => {
    setOpening(id);
    try {
      const link = await documentsApi.fileLink(id);
      window.open(link.url, "_blank", "noopener");
    } finally {
      setOpening(null);
    }
  };

  return (
    <section aria-label="Files" className={`${card} flex flex-col gap-3`}>
      {docs.isPending && <p role="status" className="text-sm text-muted">Loading files…</p>}
      {docs.data && mine.length === 0 && <p className="text-sm text-muted">No files linked to this plan yet. Add an e-ticket, a syllabus or your notes.</p>}
      {mine.length > 0 && (
        <ul className="flex flex-col divide-y divide-border">
          {mine.map((d) => (
            <li key={d.id} className="flex flex-wrap items-center gap-3 py-2">
              <span aria-hidden className="flex size-10 flex-none items-center justify-center rounded-lg bg-danger-soft text-xs font-bold text-danger-ink">
                PDF
              </span>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-medium">{d.title}</span>
                <span className="block text-xs text-muted">
                  {d.page_count} page{d.page_count === 1 ? "" : "s"} · added {formatDay(d.created_at)}
                </span>
              </span>
              {d.has_file && (
                <button type="button" onClick={() => open(d.id)} disabled={opening === d.id} className="min-h-11 rounded-xl border border-border px-3 text-sm">
                  {opening === d.id ? "Opening…" : "Open"}
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      <input
        ref={input}
        type="file"
        accept="application/pdf"
        className="sr-only"
        aria-label="Add a PDF to this plan"
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) upload.mutate(file);
          e.target.value = "";
        }}
      />
      <button
        type="button"
        onClick={() => input.current?.click()}
        disabled={upload.isPending}
        className="min-h-11 self-start rounded-xl bg-accent px-4 text-sm font-semibold text-white disabled:opacity-60"
      >
        {upload.isPending ? "Reading the file…" : "+ Add a PDF"}
      </button>
      <p className="text-xs text-muted">PDF, up to {MAX_UPLOAD_MB} MB. Ask about it from any Ask AIm box: "When does my flight land?" finds it in the e-ticket.</p>
      {upload.isError && <p role="alert" className="text-sm text-danger-ink">{upload.error.message}</p>}
      {kept?.relevance && (
        <div role="status" aria-label="Kept in your Library" className="flex flex-col gap-2 rounded-xl border border-accent-line bg-accent-soft p-3 text-sm">
          <p>
            This looks like {kept.relevance.about || "something else"}, not your “{kept.relevance.goal_title}” plan, so I kept it in your
            Library.
          </p>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => attach.mutate({ documentId: kept.id, goalId })}
              disabled={attach.isPending}
              className="min-h-11 rounded-xl border border-border px-3 font-medium"
            >
              {attach.isPending ? "Adding…" : "Use it for this plan anyway"}
            </button>
            <Link to="/library" className="flex min-h-11 items-center rounded-xl px-3 text-accent underline">
              Open the Library
            </Link>
          </div>
          {attach.isError && <p role="alert" className="text-danger-ink">{attach.error.message}</p>}
        </div>
      )}
    </section>
  );
}

interface HistoryRow {
  key: string;
  title: string;
  at: string;
  status?: string;
  undo?: () => Promise<unknown>;
}

const STATUS: Record<string, string> = { applied: "Applied", undone: "Undone", rejected: "Kept as it was", proposed: "Waiting for you" };

export function PlanChanges({ goal }: { goal: Goal }) {
  const client = useQueryClient();
  const revisions = useQuery({ queryKey: ["goal-revisions", goal.id], queryFn: () => goalsApi.revisions(goal.id) });
  const replans = useQuery({ queryKey: ["goal-replans", goal.id], queryFn: () => goalsApi.replans(goal.id) });
  const undo = useMutation({
    mutationFn: (run: () => Promise<unknown>) => run(),
    onSettled: () => {
      for (const key of [["goal-revisions", goal.id], ["goal-replans", goal.id], ["calendar"], ["progress"], ["goal-steps", goal.id]]) {
        client.invalidateQueries({ queryKey: key });
      }
    },
  });

  const rows: HistoryRow[] = [
    ...(revisions.data ?? []).map((r) => ({
      key: `rev-${r.id}`,
      title: r.summary.join("; ") || "Plan edited",
      at: r.created_at,
      status: r.status,
      undo: r.can_undo ? () => goalsApi.actOnRevision(r.id, "undo") : undefined,
    })),
    ...(replans.data ?? []).map((c) => ({
      key: `pc-${c.id}`,
      title: c.reason,
      at: c.created_at ?? goal.created_at,
      status: c.status,
      undo: c.status === "applied" ? () => planChangesApi.act(c.id, "undo") : undefined,
    })),
    { key: "created", title: "Plan created", at: goal.created_at },
  ].sort((a, b) => b.at.localeCompare(a.at));

  return (
    <section aria-label="Changes" className={`${card} flex flex-col gap-2`}>
      {(revisions.isPending || replans.isPending) && <p role="status" className="text-sm text-muted">Loading changes…</p>}
      <ol className="flex flex-col">
        {rows.map((r) => (
          <li key={r.key} className="flex flex-wrap items-center gap-3 border-l-2 border-accent-line py-2 pl-3">
            <span className="min-w-0 flex-1">
              <span className="block text-sm font-medium break-words">{r.title}</span>
              <span className="block text-xs text-muted">
                {when(r.at)}
                {r.status ? ` · ${STATUS[r.status] ?? r.status}` : ""}
              </span>
            </span>
            {r.undo && (
              <button
                type="button"
                disabled={undo.isPending}
                onClick={() => undo.mutate(r.undo!)}
                className="min-h-11 rounded-xl border border-border px-3 text-sm font-medium"
              >
                Undo
              </button>
            )}
          </li>
        ))}
      </ol>
      {undo.isError && <p role="alert" className="text-sm text-danger-ink">That can't be undone any more (something later changed the same sessions).</p>}
    </section>
  );
}
