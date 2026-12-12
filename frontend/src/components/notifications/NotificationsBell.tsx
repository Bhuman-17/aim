// NotificationsBell.tsx — The notification centre: a bell with the unread count; opens the latest
// reminders ("in 15 min", "due in 3 days", "at risk") and what AIm did on its own (each Autopilot
// move with Undo). New ones are marked; "Open" goes where the notification points. Esc or a tap
// outside closes it; it always opens inside the screen (popupPlace).
// Called by: components/layout/AppLayout.tsx.  Calls: hooks/useNotifications.ts.
// Tested in: components/notifications/NotificationsBell.test.tsx, e2e/phone-states.spec.ts, e2e/layout.spec.ts.
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router";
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

const WIDTH = 352;
const EDGE = 12; // never closer than this to the edge of the screen
const GAP = 8;
const HEIGHT = 480;

interface Place {
  left: number;
  width: number;
  maxHeight: number;
  top?: number;
  bottom?: number;
}

/** Where the popup goes: below the bell and opening to the right, moved left when the screen ends there,
    and above the bell when there is clearly more room on that side. Always inside the screen. */
export function popupPlace(bell: Pick<DOMRect, "left" | "top" | "bottom">, screenWidth: number, screenHeight: number): Place {
  const width = Math.min(WIDTH, screenWidth - 2 * EDGE);
  const left = Math.max(EDGE, Math.min(bell.left, screenWidth - width - EDGE));
  const below = screenHeight - bell.bottom - GAP - EDGE;
  const above = bell.top - GAP - EDGE;
  if (below < 240 && above > below) return { left, width, bottom: screenHeight - bell.top + GAP, maxHeight: Math.min(HEIGHT, above) };
  return { left, width, top: bell.bottom + GAP, maxHeight: Math.min(HEIGHT, below) };
}

export function NotificationsBell({ className = "" }: { className?: string }) {
  const notes = useNotifications();
  const { markRead, undo } = useNotificationActions();
  const [open, setOpen] = useState(false);
  const [undone, setUndone] = useState<Set<string>>(new Set());
  const [seen, setSeen] = useState<Set<string>>(new Set());
  const unread = notes.data?.unread ?? 0;

  const bell = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const [place, setPlace] = useState<Place | null>(null);

  // The popup lives on <body> (the sidebar scrolls, so it would cut the popup off) and is placed by hand.
  useLayoutEffect(() => {
    if (!open) return;
    const follow = () => bell.current && setPlace(popupPlace(bell.current.getBoundingClientRect(), window.innerWidth, window.innerHeight));
    follow();
    window.addEventListener("resize", follow);
    window.addEventListener("scroll", follow, true);
    return () => {
      window.removeEventListener("resize", follow);
      window.removeEventListener("scroll", follow, true);
    };
  }, [open]);

  useEffect(() => {
    if (!open) return;
    panel.current?.focus({ preventScroll: true });
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setOpen(false);
      bell.current?.focus();
    };
    const onPress = (e: PointerEvent) => {
      const at = e.target as Node;
      if (!panel.current?.contains(at) && !bell.current?.contains(at)) setOpen(false);
    };
    window.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onPress);
    return () => {
      window.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onPress);
    };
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
        ref={bell}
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
      {open && place && createPortal(
        <div
          ref={panel}
          role="dialog"
          aria-label="Notifications"
          tabIndex={-1}
          style={place}
          className="aim-no-print fixed z-50 flex flex-col rounded-2xl border border-border bg-surface p-3 shadow-lg outline-none"
        >
          <div className="mb-2 flex items-center justify-between gap-2">
            <h2 className="font-semibold">Notifications</h2>
            <Link to="/you" onClick={() => setOpen(false)} className="flex min-h-11 items-center text-sm text-accent-ink underline">
              Reminder settings
            </Link>
          </div>
          {notes.data?.items.length ? (
            <ul className="flex min-h-0 flex-col gap-2 overflow-y-auto">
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
        </div>,
        document.body,
      )}
    </div>
  );
}
