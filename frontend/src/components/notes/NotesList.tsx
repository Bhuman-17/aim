// NotesList.tsx — "Your notes": every uploaded PDF with its pages, Open (when the PDF is kept) and Delete.
// Called by: pages/NotesPage.tsx, pages/SettingsPage.tsx.  Calls: hooks/useDocuments.ts, components/notes/NoteCitation.tsx.
// Tested in: components/chat/NotesPicker.test.tsx.
// Deleting a PDF also deletes its searchable pieces; plan steps that cited it keep their label.
import { useState } from "react";
import { useDeleteDocument, useDocuments } from "../../hooks/useDocuments";
import { NoteCitation } from "./NoteCitation";
import { EmptyState } from "../common/EmptyState";
import { ListSkeleton } from "../common/Skeleton";

export function NotesList() {
  const documents = useDocuments();
  const remove = useDeleteDocument();
  const [confirming, setConfirming] = useState<string | null>(null);
  const all = documents.data ?? [];

  return (
    <section aria-labelledby="notes-heading" className="flex flex-col gap-3 rounded-2xl border border-border bg-surface p-4">
      <div>
        <h2 id="notes-heading" className="font-semibold">Your notes</h2>
        <p className="text-sm text-muted">Your PDFs. Only you can see them.</p>
      </div>
      {documents.isLoading && <ListSkeleton rows={3} />}
      {documents.isSuccess && all.length === 0 && (
        <EmptyState title="No notes yet" action={{ to: "/plans/new", label: "Open the Chat" }}>
          Upload a PDF here, or attach one in the chat with the Notes button. AIm then cites its pages in your plan.
        </EmptyState>
      )}
      <ul className="flex flex-col divide-y divide-border">
        {all.map((doc) => (
          <li key={doc.id} className="flex items-center gap-3 py-2">
            <div className="min-w-0 flex-1">
              <p className="truncate font-medium">{doc.title}</p>
              <p className="text-xs text-muted">
                {doc.page_count === 1 ? "1 page" : `${doc.page_count} pages`} · {new Date(doc.created_at).toLocaleDateString()}
              </p>
            </div>
            {doc.has_file && confirming !== doc.id && (
              <NoteCitation
                documentId={doc.id}
                label={`Open ${doc.title}`}
                className="rounded-xl border border-border px-3 text-sm no-underline"
              >
                Open
              </NoteCitation>
            )}
            {confirming === doc.id ? (
              <span className="flex gap-1">
                <button
                  className="min-h-11 rounded-xl bg-care px-3 text-sm font-medium text-care-ink disabled:opacity-50"
                  disabled={remove.isPending}
                  onClick={() => remove.mutate(doc.id, { onSettled: () => setConfirming(null) })}
                >
                  Delete
                </button>
                <button className="min-h-11 px-3 text-sm text-muted underline" onClick={() => setConfirming(null)}>
                  Keep
                </button>
              </span>
            ) : (
              <button
                aria-label={`Delete ${doc.title}`}
                className="min-h-11 rounded-xl border border-border px-3 text-sm text-care-ink"
                onClick={() => setConfirming(doc.id)}
              >
                Delete
              </button>
            )}
          </li>
        ))}
      </ul>
      {remove.error && <p role="alert" className="rounded-xl bg-care px-3 py-2 text-sm text-care-ink">{remove.error.message}</p>}
    </section>
  );
}
