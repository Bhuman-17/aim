// UploadPdf.tsx — The "Upload a PDF" button with its size check, progress word and messages.
// Called by: pages/NotesPage.tsx (Library), components/chat/NotesPicker.tsx.  Calls: hooks/useDocuments.ts.
// Tested in: components/chat/NotesPicker.test.tsx, pages/NotesPage.test.tsx.
import { useRef, useState } from "react";
import { isLimitReached } from "../../api/apiClient";
import { MAX_UPLOAD_MB } from "../../api/documentsApi";
import { useUploadDocument } from "../../hooks/useDocuments";

type Uploaded = NonNullable<ReturnType<typeof useUploadDocument>["data"]>;

interface Props {
  primary?: boolean;
  onUploaded?: (document: Uploaded) => void;
}

export function UploadPdf({ primary, onUploaded }: Props) {
  const upload = useUploadDocument();
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null); // a used-up daily AI limit: calm, not red
  const fileRef = useRef<HTMLInputElement>(null);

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
        onUploaded?.(doc);
        if (doc.note) setNotice(doc.note); // saved, but the PDF itself couldn't be kept
      },
      onError: (e) =>
        isLimitReached(e) ? setNotice(e.message) : setError(e instanceof Error ? e.message : "That file couldn't be uploaded."),
    });
  };

  return (
    <div className="flex flex-col gap-2">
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
        className={
          primary
            ? "min-h-11 self-start rounded-xl bg-accent px-5 text-sm font-semibold text-white disabled:opacity-50"
            : "min-h-11 self-start rounded-xl border border-accent px-4 text-sm font-medium text-accent disabled:opacity-50"
        }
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
  );
}
