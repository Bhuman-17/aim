// AddEventSheet.tsx — Add an event: opened by tapping a free time on the calendar (times prefilled)
// or by the "Add event" button. It can repeat (every day / weekday / week: an RFC 5545 rule).
// A bottom sheet on phones, a centred dialog on laptops; Esc closes.
// Called by: pages/CalendarPage.tsx.  Tested in: components/calendar/ItemSheet.test.tsx (same patterns).
import { useEffect, useState, type FormEvent } from "react";
import { localInputToIso, toLocalInput } from "../../utils/time";

interface Props {
  start: Date;
  end: Date;
  busy?: boolean;
  error?: string | null;
  onSave: (event: { title: string; starts_at: string; ends_at: string; recurrence?: string | null }) => void;
  onClose: () => void;
}

const DAY_CODES = ["SU", "MO", "TU", "WE", "TH", "FR", "SA"];
const REPEATS: Record<string, (start: Date) => string | null> = {
  never: () => null,
  daily: () => "FREQ=DAILY",
  weekdays: () => "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR",
  weekly: (start) => `FREQ=WEEKLY;BYDAY=${DAY_CODES[start.getDay()]}`,
};

export function AddEventSheet({ start, end, busy, error, onSave, onClose }: Props) {
  const [title, setTitle] = useState("");
  const [from, setFrom] = useState(toLocalInput(start));
  const [to, setTo] = useState(toLocalInput(end));
  const [repeats, setRepeats] = useState("never");

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const startsAt = localInputToIso(from);
    onSave({
      title: title.trim(),
      starts_at: startsAt,
      ends_at: localInputToIso(to),
      recurrence: REPEATS[repeats](new Date(startsAt)),
    });
  };

  return (
    <div className="fixed inset-0 z-40 flex items-end justify-center bg-ink/30 md:items-center" onClick={onClose}>
      <form
        role="dialog"
        aria-modal="true"
        aria-labelledby="add-event-title"
        onSubmit={submit}
        onClick={(e) => e.stopPropagation()}
        className="flex w-full max-w-md flex-col gap-3 rounded-t-2xl bg-surface p-5 pb-8 shadow-lg md:rounded-2xl md:pb-5"
      >
        <h2 id="add-event-title" className="text-lg font-semibold">
          Add an event
        </h2>
        {error && <p className="rounded-lg bg-care px-3 py-2 text-sm text-care-ink">{error}</p>}
        <label className="flex flex-col gap-1 text-sm">
          What
          <input
            required
            autoFocus
            maxLength={300}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Meet a friend"
            className="min-h-11 rounded-xl border border-border px-3 text-base"
          />
        </label>
        <div className="grid gap-2 sm:grid-cols-2">
          <label className="flex flex-col gap-1 text-sm">
            From
            <input
              required
              type="datetime-local"
              value={from}
              onChange={(e) => setFrom(e.target.value)}
              className="min-h-11 rounded-xl border border-border px-3"
            />
          </label>
          <label className="flex flex-col gap-1 text-sm">
            To
            <input
              required
              type="datetime-local"
              value={to}
              min={from}
              onChange={(e) => setTo(e.target.value)}
              className="min-h-11 rounded-xl border border-border px-3"
            />
          </label>
        </div>
        <label className="flex flex-col gap-1 text-sm">
          Repeats
          <select value={repeats} onChange={(e) => setRepeats(e.target.value)} className="min-h-11 rounded-xl border border-border bg-surface px-3">
            <option value="never">Never</option>
            <option value="daily">Every day</option>
            <option value="weekdays">Every weekday (Mon–Fri)</option>
            <option value="weekly">Every week on this day</option>
          </select>
        </label>
        <p className="text-xs text-muted">If it clashes with your plan, AIm suggests new times for the work.</p>
        <div className="flex gap-2">
          <button disabled={busy} className="min-h-11 flex-1 rounded-xl bg-accent px-4 font-medium text-white disabled:opacity-60">
            Add event
          </button>
          <button type="button" onClick={onClose} className="min-h-11 rounded-xl px-4 text-muted hover:bg-routine">
            Cancel
          </button>
        </div>
      </form>
    </div>
  );
}
