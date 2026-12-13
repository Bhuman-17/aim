// NotesPage.tsx — "Library": the user's PDFs, with Upload, Open, Delete, "Ask your files" (all of them) and
// "Ask about this file" (one). PDFs only: photos and screenshots can't be read yet.
// Called by: App.tsx (route "/library").
// Calls: components/notes/NotesList.tsx, components/notes/UploadPdf.tsx, components/notes/AskFiles.tsx.
// Tested in: pages/NotesPage.test.tsx, components/notes/AskFiles.test.tsx, e2e/phone-a11y.spec.ts,
// e2e/library-ask.spec.ts (390 px and 1280 px).
import { useState } from "react";
import { MAX_UPLOAD_MB } from "../api/documentsApi";
import { PageHeader } from "../components/common/PageHeader";
import { AskFiles, type AskScope } from "../components/notes/AskFiles";
import { NotesList } from "../components/notes/NotesList";
import { UploadPdf } from "../components/notes/UploadPdf";
import { LIBRARY } from "../content/pages";
import { useDocuments } from "../hooks/useDocuments";

export function NotesPage() {
  const documents = useDocuments();
  const [scope, setScope] = useState<AskScope | null>(null);
  const hasFiles = (documents.data?.length ?? 0) > 0;
  return (
    <div className="flex flex-col gap-4">
      <header>
        <PageHeader
          title={LIBRARY.title}
          hint={`Your PDFs, up to ${MAX_UPLOAD_MB} MB each. Ask about them and AIm answers with the page.`}
        />
      </header>
      <UploadPdf primary />
      {hasFiles && (
        <AskFiles scope={scope} onClearScope={() => setScope(null)} />
      )}
      <NotesList onAsk={setScope} />
    </div>
  );
}
