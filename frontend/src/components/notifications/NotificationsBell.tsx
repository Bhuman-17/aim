// NotificationsBell.tsx — The notification centre: a bell with the unread count; opens the latest
// reminders ("in 15 min", "due in 3 days", "at risk") and what AIm did on its own (each Autopilot
// move with Undo). New ones are marked; "Open" goes where the notification points. Esc closes it.
// Called by: components/layout/AppLayout.tsx.  Calls: hooks/useNotifications.ts.
// Tested in: components/notifications/NotificationsBell.test.tsx, by hand at 390 / 1280 px.
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useNotificationActions, useNotifications } from "../../hooks/useNotifications";

function BellIcon() {
  return (
    <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" />
      <path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" />
    </svg>
  );
}

const when = (iso: string) =>
  new Date(iso).toLocaleString(undefined, { weekday: "short", hour: "2-digit", minute: "2-digit" });

export function NotificationsBell({ className = "" }: { className?: string }) {
  const notes = useNotifications();
  const { markRead, undo } = useNotificationActions();
  const [open, setOpen] = useState(false);
  const [undone, setUndone] = useState<Set<string>>(new Set());
  const [seen, setSeen] = useState<Set<string>>(new Set());
  const unread = notes.data?.unread ?? 0;

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  const toggle = () => {
    const next = !open;
    // What was already read before this opening; the rest is shown as new until the next opening.
    if (next) setSeen(new Set((notes.data?.items ?? []).filter((n) => n.read_at).map((n) => n.id)));
    setOpen(next);
    if (next && unread > 0) markRead.mutate(undefined);
  };

  return (
    <div className={`relative ${className}`}>
      <button
        type="button"
        onClick={toggle}
        aria-expanded={open}
        aria-label={unread ? `Notifications, ${unread} new` : "Notifications"}
        className="relative flex min-h-11 min-w-11 items-center justify-center rounded-xl text-muted hover:bg-accent-soft"
      >
        <BellIcon />
        {unread > 0 && (
          <span className="absolute right-1 top-1 min-w-5 rounded-full bg-accent px-1 text-center text-xs font-semibold text-white">
            {unread}
          </span>
        )}
      </button>
      {open && (
        <div
          role="dialog"
          aria-label="Notifications"
          className="absolute right-0 z-40 mt-2 w-[min(22rem,calc(100vw-2rem))] rounded-2xl border border-border bg-surface p-3 shadow-lg"
        >
          <div className="mb-2 flex items-center justify-between gap-2">
            <h2 className="font-semibold">Notifications</h2>
            <Link to="/settings" onClick={() => setOpen(false)} className="flex min-h-11 items-center text-sm text-accent-ink underline">
              Reminder settings
            </Link>
          </div>
          {notes.data?.items.length ? (
            <ul className="flex max-h-96 flex-col gap-2 overflow-y-auto">
              {notes.data.items.map((n) => (
                <li key={n.id} className={`rounded-xl border p-3 ${seen.has(n.id) ? "border-border" : "border-accent bg-accent-soft"}`}>
                  <p className="font-medium">
                    {!seen.has(n.id) && <span className="sr-only">New: </span>}
                    {n.title}
                  </p>
                  {n.body && <p className="text-sm text-muted">{n.body}</p>}
                  <div className="mt-2 flex items-center justify-between gap-2">
                    <span className="text-xs text-muted">{when(n.created_at)}</span>
                    {n.link && (
                      <Link to={n.link} onClick={() => setOpen(false)} className="flex min-h-11 items-center rounded-xl border border-border px-3 text-sm font-medium">
                        Open
                      </Link>
                    )}
                    {n.plan_change_id &&
                      (undone.has(n.id) ? (
                        <span className="text-sm text-muted">Undone</span>
                      ) : (
                        <button
                          type="button"
                          disabled={undo.isPending}
                          onClick={() =>
                            undo.mutate(n.plan_change_id as string, {
                              onSuccess: () => setUndone(new Set(undone).add(n.id)),
                            })
                          }
                          className="min-h-11 rounded-xl border border-border px-3 text-sm font-medium"
                        >
                          Undo
                        </button>
                      ))}
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-muted">Nothing yet. Reminders before sessions and deadlines show up here, and so does anything AIm does on its own.</p>
          )}
          {undo.error && <p className="mt-2 text-sm text-care-ink">{undo.error.message}</p>}
        </div>
      )}
    </div>
  );
}
