// NotesPage.tsx — "Notes": every PDF the user attached in the chat, with Open and Delete, and a way
// back to the chat to ask about them ("Explain X from my notes").
// Called by: App.tsx (route "/library").  Calls: components/notes/NotesList.tsx.
// Tested in: e2e/phone-a11y.spec.ts (page renders at 390 px and 1280 px).
import { PageHeader } from "../components/common/PageHeader";
import { LIBRARY } from "../content/pages";
import { Link } from "react-router";
import { NotesList } from "../components/notes/NotesList";

export function NotesPage() {
  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-4">
      <header>
        <PageHeader title={LIBRARY.title} hint="Your PDFs, photos and screenshots. Ask about them and AIm answers with the page." />
      </header>
      <NotesList />
      <Link to="/plans/new" className="inline-flex min-h-11 items-center self-start rounded-xl bg-accent px-5 text-sm font-semibold text-white no-underline">
        Ask about my notes
      </Link>
    </div>
  );
}
