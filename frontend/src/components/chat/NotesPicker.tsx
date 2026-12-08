// NotesPicker.tsx — Attach your notes (PDFs) to the chat: pick uploaded ones or upload a new PDF.
// Called by: pages/ChatPage.tsx (above the message box).  Calls: hooks/useDocuments.ts.
// Tested in: components/chat/NotesPicker.test.tsx.
// Attached notes show as chips; AIm searches only those when planning or explaining
// ("Explain osmosis from my notes") and cites their pages. At most 5 at once (the API's limit).
import { useRef, useState } from "react";
import { isLimitReached } from "../../api/apiClient";
import { MAX_UPLOAD_MB } from "../../api/documentsApi";
import { useDocuments, useUploadDocument } from "../../hooks/useDocuments";

export const MAX_ATTACHED = 5;

interface Props {
  attached: string[];
  onChange: (documentIds: string[]) => void;
  disabled?: boolean;
}

export function NotesPicker({ attached, onChange, disabled }: Props) {
  const documents = useDocuments();
  const upload = useUploadDocument();
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null); // a used-up daily AI limit: calm, not red
  const fileRef = useRef<HTMLInputElement>(null);
  const all = documents.data ?? [];
  const byId = new Map(all.map((d) => [d.id, d]));
  const full = attached.length >= MAX_ATTACHED;

  const toggle = (id: string) =>
    onChange(attached.includes(id) ? attached.filter((a) => a !== id) : full ? attached : [...attached, id]);

  const onFile = (file: File | undefined) => {
    setError(null);
    setNotice(null);
    if (!file) return;
    if (file.size > MAX_UPLOAD_MB * 1024 * 1024) {
      setError(`That file is over ${MAX_UPLOAD_MB} MB.`);
      return;
    }
    upload.mutate(file, {
      onSuccess: (doc) => {
        if (!full) onChange([...attached, doc.id]);
        if (doc.note) setNotice(doc.note); // saved, but the PDF itself couldn't be kept
      },
      onError: (e) =>
        isLimitReached(e) ? setNotice(e.message) : setError(e instanceof Error ? e.message : "That file couldn't be uploaded."),
    });
  };

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          aria-expanded={open}
          aria-controls="notes-panel"
          disabled={disabled}
          onClick={() => setOpen(!open)}
          className="flex min-h-11 items-center gap-2 rounded-full border border-border px-4 text-sm hover:border-accent disabled:opacity-50"
        >
          <svg aria-hidden="true" viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
            <path d="m21 11-8.5 8.5a5 5 0 0 1-7-7L14 4a3.5 3.5 0 0 1 5 5l-8.5 8.5a2 2 0 0 1-3-3L15 7" />
          </svg>
          Notes{attached.length > 0 ? ` (${attached.length})` : ""}
        </button>
        {attached.map((id) => (
          <span key={id} className="flex min-h-11 items-center gap-1 rounded-full bg-accent-soft pl-3 text-sm text-accent-ink">
            <span className="max-w-[12rem] truncate">{byId.get(id)?.title ?? "Notes"}</span>
            <button
              type="button"
              aria-label={`Detach ${byId.get(id)?.title ?? "notes"}`}
              onClick={() => toggle(id)}
              className="flex h-11 w-11 items-center justify-center rounded-full"
            >
              ×
            </button>
          </span>
        ))}
      </div>

      {open && (
        <div id="notes-panel" className="flex flex-col gap-2 rounded-2xl border border-border bg-surface p-3">
          <p className="text-sm text-muted">
            Attach notes and ask "Explain … from my notes", or plan a goal from them. Text PDFs only, up to {MAX_UPLOAD_MB} MB.
          </p>
          {all.length > 0 && (
            <ul className="flex max-h-56 flex-col gap-1 overflow-y-auto">
              {all.map((doc) => {
                const on = attached.includes(doc.id);
                return (
                  <li key={doc.id}>
                    <label className="flex min-h-11 cursor-pointer items-center gap-3 rounded-xl px-2 hover:bg-accent-soft">
                      <input
                        type="checkbox"
                        checked={on}
                        disabled={!on && full}
                        onChange={() => toggle(doc.id)}
                        className="h-5 w-5 accent-[var(--color-accent)]"
                      />
                      <span className="min-w-0 flex-1 truncate">{doc.title}</span>
                      <span className="shrink-0 text-xs text-muted">{doc.page_count} p.</span>
                    </label>
                  </li>
                );
              })}
            </ul>
          )}
          {full && <p className="text-xs text-muted">Up to {MAX_ATTACHED} notes at once.</p>}
          <input
            ref={fileRef}
            type="file"
            accept="application/pdf,.pdf"
            className="sr-only"
            aria-label="Upload a PDF"
            tabIndex={-1}
            onChange={(e) => {
              onFile(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
          <button
            type="button"
            disabled={upload.isPending}
            onClick={() => fileRef.current?.click()}
            className="min-h-11 self-start rounded-xl border border-accent px-4 text-sm font-medium text-accent disabled:opacity-50"
          >
            {upload.isPending ? "Reading your PDF…" : "Upload a PDF"}
          </button>
          {error && (
            <p role="alert" className="rounded-lg bg-care px-3 py-2 text-sm text-care-ink">
              {error}
            </p>
          )}
          {notice && (
            <p role="status" className="rounded-lg bg-accent-soft px-3 py-2 text-sm text-accent-ink">
              {notice}
            </p>
          )}
        </div>
      )}
    </div>
  );
}
