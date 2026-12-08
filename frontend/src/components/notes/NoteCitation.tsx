// NoteCitation.tsx — A "[p. N]" citation that opens your own kept PDF at page N, and CitedText, which
// turns every "[p. N]" in an answer into one.
// Called by: components/chat/PlanPreviewCard.tsx, pages/ChatPage.tsx, components/notes/NotesList.tsx.
// Calls: hooks/useDocuments.ts, api/documentsApi.ts.  Tested in: NoteCitation.test.tsx.
// Only documents whose PDF was kept (`has_file`) are clickable; older ones (or with no file storage)
// stay plain text, exactly as before. The link is a 5-minute signed URL fetched on click; the tab
// is opened first, inside the click, so pop-up blockers (Safari) allow it.
import { useState, type ReactNode } from "react";
import { documentsApi } from "../../api/documentsApi";
import { useDocuments } from "../../hooks/useDocuments";

/** Open the user's own PDF in a new tab, at `page` when given. */
export async function openNotePage(documentId: string, page?: number): Promise<void> {
  const tab = window.open("", "_blank");
  try {
    const { url } = await documentsApi.fileLink(documentId);
    const target = page ? `${url}#page=${page}` : url;
    if (tab) {
      tab.opener = null;
      tab.location.href = target;
    } else {
      window.location.assign(target);
    }
  } catch (error) {
    tab?.close();
    throw error;
  }
}

export function useHasFile(documentId: string | undefined): boolean {
  const documents = useDocuments();
  return !!documentId && !!documents.data?.some((d) => d.id === documentId && d.has_file);
}

interface Props {
  documentId?: string;
  page?: number;
  children: ReactNode;
  className?: string;
  label?: string; // the button's accessible name, when the visible text alone isn't enough
}

export function NoteCitation({ documentId, page, children, className = "", label }: Props) {
  const hasFile = useHasFile(documentId);
  const [error, setError] = useState<string | null>(null);
  if (!hasFile || !documentId) return <span className={className}>{children}</span>;
  return (
    <>
      <button
        type="button"
        className={`inline-flex min-h-11 items-center text-left underline decoration-dotted underline-offset-2 ${className}`}
        aria-label={label}
        title={page ? `Open the PDF at page ${page}` : "Open the PDF"}
        onClick={() => {
          setError(null);
          openNotePage(documentId, page).catch((e) =>
            setError(e instanceof Error ? e.message : "That PDF couldn't be opened."),
          );
        }}
      >
        {children}
      </button>
      {error && (
        <span role="alert" className="ml-1 text-care-ink">
          {error}
        </span>
      )}
    </>
  );
}

const CITATION = /\[p\. (\d+)\]/g;

/** `text` with every "[p. N]" as a NoteCitation into `documentId` (plain text when it has no file). */
export function CitedText({ text, documentId }: { text: string; documentId?: string }) {
  const hasFile = useHasFile(documentId);
  if (!hasFile) return <>{text}</>;
  const parts: ReactNode[] = [];
  let last = 0;
  for (const match of text.matchAll(CITATION)) {
    const at = match.index ?? 0;
    parts.push(text.slice(last, at));
    parts.push(
      <NoteCitation key={at} documentId={documentId} page={Number(match[1])} className="text-accent-ink">
        {match[0]}
      </NoteCitation>,
    );
    last = at + match[0].length;
  }
  parts.push(text.slice(last));
  return <>{parts}</>;
}
