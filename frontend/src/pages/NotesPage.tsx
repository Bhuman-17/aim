// NotesPage.tsx — "Library": the user's PDFs, with Upload, Open and Delete, and a way to the chat to ask
// about them ("Explain X from my notes"). PDFs only: photos and screenshots can't be read yet.
// Called by: App.tsx (route "/library").  Calls: components/notes/NotesList.tsx, components/notes/UploadPdf.tsx.
// Tested in: pages/NotesPage.test.tsx, e2e/phone-a11y.spec.ts (page renders at 390 px and 1280 px).
import { Link } from "react-router";
import { MAX_UPLOAD_MB } from "../api/documentsApi";
import { PageHeader } from "../components/common/PageHeader";
import { NotesList } from "../components/notes/NotesList";
import { UploadPdf } from "../components/notes/UploadPdf";
import { LIBRARY } from "../content/pages";

export function NotesPage() {
  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-4">
      <header>
        <PageHeader title={LIBRARY.title} hint={`Your PDFs, up to ${MAX_UPLOAD_MB} MB each. Ask about them and AIm answers with the page.`} />
      </header>
      <UploadPdf primary />
      <NotesList />
      <Link to="/plans/new" className="inline-flex min-h-11 items-center self-start rounded-xl border border-accent px-5 text-sm font-semibold text-accent-ink no-underline">
        Ask about my notes
      </Link>
    </div>
  );
}
