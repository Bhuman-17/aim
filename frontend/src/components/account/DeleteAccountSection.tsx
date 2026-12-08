// DeleteAccountSection.tsx — "Delete my account" on the You page, confirmed by typing DELETE.
// Called by: pages/SettingsPage.tsx.  Calls: api/pilotApi.ts (POST /me/delete-account), auth/session.ts.
// Tested in: components/account/DeleteAccountSection.test.tsx.
// The server deletes only this user's own data (migration 0008): teams they own are deleted like
// "Delete team" (shared goals go back to the people who shared them), teams they're in are left.
// After deleting, the user is signed out; signing in again starts a new, empty account.
import { useMutation } from "@tanstack/react-query";
import { useId, useState, type FormEvent } from "react";
import { meApi } from "../../api/pilotApi";
import { signOut } from "../../auth/session";

export const CONFIRM_WORD = "DELETE";

export function DeleteAccountSection() {
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const inputId = useId();
  const remove = useMutation({ mutationFn: () => meApi.deleteAccount(CONFIRM_WORD) });
  const matches = typed.trim() === CONFIRM_WORD;

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (matches) remove.mutate();
  };

  if (remove.isSuccess) {
    return (
      <section role="status" className="flex flex-col gap-3 rounded-2xl border border-border bg-surface p-4">
        <h2 className="font-semibold">Your account is deleted</h2>
        <p className="text-sm text-muted">
          Your goals, calendar, notes and chats are gone. Teammates keep their own goals and calendars.
        </p>
        <button className="min-h-11 self-start rounded-xl bg-accent px-4 text-sm font-medium text-white" onClick={signOut}>
          Close
        </button>
      </section>
    );
  }

  return (
    <section aria-labelledby="delete-account-heading" className="flex flex-col gap-2 rounded-2xl border border-border bg-surface p-4">
      <h2 id="delete-account-heading" className="font-semibold">
        Delete my account
      </h2>
      <p className="text-sm text-muted">
        Deletes your goals, plans, calendar, notes, chats and settings. This can't be undone. Teams you own are deleted:
        every shared goal goes back to the person who shared it. You leave the other teams. Nobody else's goals or calendar
        are deleted.
      </p>
      {open ? (
        <form onSubmit={submit} className="flex flex-col gap-2">
          <label htmlFor={inputId} className="text-sm">
            Type <strong>{CONFIRM_WORD}</strong> to confirm
          </label>
          <input
            id={inputId}
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
            autoComplete="off"
            autoCapitalize="characters"
            spellCheck={false}
            className="min-h-11 rounded-xl border border-border bg-surface px-3"
          />
          <div className="flex flex-wrap gap-2">
            <button
              type="submit"
              disabled={!matches || remove.isPending}
              className="min-h-11 rounded-xl bg-care px-4 text-sm font-medium text-care-ink disabled:opacity-50"
            >
              {remove.isPending ? "Deleting…" : "Delete my account"}
            </button>
            <button
              type="button"
              className="min-h-11 px-2 text-sm text-muted underline"
              onClick={() => {
                setOpen(false);
                setTyped("");
                remove.reset();
              }}
            >
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <button
          className="min-h-11 self-start rounded-xl border border-border px-4 text-sm text-care-ink"
          onClick={() => setOpen(true)}
        >
          Delete my account…
        </button>
      )}
      {remove.error && (
        <p role="alert" className="rounded-xl bg-care px-3 py-2 text-sm text-care-ink">
          {remove.error.message}
        </p>
      )}
    </section>
  );
}
