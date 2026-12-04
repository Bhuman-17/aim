// ItemSheet.tsx — Tap a calendar item: for a work session, mark it done / partly done / missed;
// for an event, delete it (a repeating one: only this time, or all of them). A bottom sheet on phones, a centred dialog on laptops; Esc closes.
// Called by: pages/CalendarPage.tsx.  Tested in: components/calendar/ItemSheet.test.tsx.
import { useEffect, useState, type FormEvent } from "react";
import type { CalendarItem, SessionMark } from "../../types/api";
import { formatDay, formatTime } from "../../utils/time";

interface Props {
  item: CalendarItem;
  busy?: boolean;
  error?: string | null;
  onMark: (mark: SessionMark) => void;
  onDelete: (scope?: "this" | "all") => void;
  onClose: () => void;
}

const STATUS_TEXT: Record<string, string> = {
  done: "Done",
  partial: "Partly done",
  missed: "Missed",
  planned: "Planned",
};

export function ItemSheet({ item, busy, error, onMark, onDelete, onClose }: Props) {
  const [partial, setPartial] = useState(false);
  const [minutes, setMinutes] = useState("");
  const isSession = item.item_type === "work_session";
  const planned = Math.round((new Date(item.ends_at).getTime() - new Date(item.starts_at).getTime()) / 60000);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const submitPartial = (e: FormEvent) => {
    e.preventDefault();
    onMark({ status: "partial", actual_minutes: Number(minutes) });
  };

  return (
    <div className="fixed inset-0 z-40 flex items-end justify-center bg-ink/30 md:items-center" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="item-sheet-title"
        onClick={(e) => e.stopPropagation()}
        className="flex w-full max-w-md flex-col gap-3 rounded-t-2xl bg-surface p-5 pb-8 shadow-lg md:rounded-2xl md:pb-5"
      >
        <header>
          <p className="text-sm text-muted">
            {formatDay(item.starts_at)} · {formatTime(item.starts_at)}–{formatTime(item.ends_at)}
            {isSession && item.status ? ` · ${STATUS_TEXT[item.status] ?? item.status}` : ""}
          </p>
          <h2 id="item-sheet-title" className="text-lg font-semibold">
            {item.title}
          </h2>
        </header>

        {error && <p className="rounded-lg bg-care px-3 py-2 text-sm text-care-ink">{error}</p>}

        {isSession && item.status === "planned" && !partial && (
          <div className="grid grid-cols-3 gap-2">
            <button
              disabled={busy}
              onClick={() => onMark({ status: "done" })}
              className="min-h-11 rounded-xl bg-success px-3 font-medium text-white disabled:opacity-60"
            >
              Done
            </button>
            <button
              disabled={busy}
              onClick={() => setPartial(true)}
              className="min-h-11 rounded-xl border border-border px-3 font-medium disabled:opacity-60"
            >
              Partly
            </button>
            <button
              disabled={busy}
              onClick={() => onMark({ status: "missed" })}
              className="min-h-11 rounded-xl border border-border px-3 font-medium disabled:opacity-60"
            >
              Missed
            </button>
          </div>
        )}

        {isSession && partial && (
          <form onSubmit={submitPartial} className="flex flex-col gap-2">
            <label htmlFor="partial-minutes" className="text-sm">
              How many of the {planned} minutes did you do?
            </label>
            <div className="flex gap-2">
              <input
                id="partial-minutes"
                type="number"
                inputMode="numeric"
                min={0}
                max={planned - 1}
                required
                autoFocus
                value={minutes}
                onChange={(e) => setMinutes(e.target.value)}
                className="min-h-11 w-24 rounded-xl border border-border px-3"
              />
              <button disabled={busy} className="min-h-11 flex-1 rounded-xl bg-accent px-4 font-medium text-white disabled:opacity-60">
                Save and re-plan the rest
              </button>
            </div>
          </form>
        )}

        {isSession && item.status === "planned" && (
          <p className="text-xs text-muted">Missed or partly done work gets new time before the deadline. Drag a session to move it yourself.</p>
        )}

        {!isSession && !item.recurring && (
          <button
            disabled={busy}
            onClick={() => onDelete()}
            className="min-h-11 rounded-xl border border-border px-4 font-medium text-care-ink disabled:opacity-60"
          >
            Delete event
          </button>
        )}
        {!isSession && item.recurring && (
          <>
            <p className="text-sm text-muted">This event repeats. Drag it to move it.</p>
            <div className="grid grid-cols-2 gap-2">
              <button
                disabled={busy}
                onClick={() => onDelete("this")}
                className="min-h-11 rounded-xl border border-border px-3 font-medium text-care-ink disabled:opacity-60"
              >
                Delete this one
              </button>
              <button
                disabled={busy}
                onClick={() => onDelete("all")}
                className="min-h-11 rounded-xl border border-border px-3 font-medium text-care-ink disabled:opacity-60"
              >
                Delete all
              </button>
            </div>
          </>
        )}

        <button onClick={onClose} className="min-h-11 rounded-xl px-4 text-muted hover:bg-routine">
          Close
        </button>
      </div>
    </div>
  );
}
