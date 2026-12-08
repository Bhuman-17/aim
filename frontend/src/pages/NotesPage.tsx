// NotesPage.tsx — "Notes": every PDF the user attached in the chat, with Open and Delete, and a way
// back to the chat to ask about them ("Explain X from my notes").
// Called by: App.tsx (route "/notes").  Calls: components/notes/NotesList.tsx.
// Tested in: e2e/phone-a11y.spec.ts (page renders at 390 px and 1280 px).
import { Link } from "react-router-dom";
import { NotesList } from "../components/notes/NotesList";

export function NotesPage() {
  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-4">
      <header>
        <h1 className="font-display text-2xl font-semibold">Notes</h1>
        <p className="mt-1 text-sm text-muted">
          Attach a PDF in the chat, then ask things like "Explain recursion from my notes". AIm answers with the page.
        </p>
      </header>
      <NotesList />
      <Link to="/chat" className="inline-flex min-h-11 items-center self-start rounded-xl bg-accent px-5 text-sm font-semibold text-white no-underline">
        Ask about my notes
      </Link>
    </div>
  );
}
