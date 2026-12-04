// ReplanCard.tsx — After a clash or a missed session: which sessions move from -> to, whether the plan
// still fits, and "Move them" / "Choose times"; once applied, one-tap Undo.
// Called by: pages/CalendarPage.tsx.  Tested in: components/calendar/ReplanCard.test.tsx.
// Every time and minute shown comes from the backend replanner skill.
import type { PlanChange, PlanChangeItem } from "../../types/api";
import { formatDay, formatTime } from "../../utils/time";

interface Props {
  change: PlanChange;
  busy?: boolean;
  onApprove: () => void;
  onReject: () => void;
  onUndo: () => void;
  onClose: () => void;
}

const when = (r: { starts_at: string; ends_at: string }) =>
  `${formatDay(r.starts_at)} ${formatTime(r.starts_at)}–${formatTime(r.ends_at)}`;

function describe(item: PlanChangeItem): string {
  if (item.action === "keep") return "You pinned this one, so it stays where it is.";
  const parts: string[] = [];
  if (item.minutes_done > 0) parts.push(`${item.minutes_done} min already done are saved`);
  if (item.action === "shorten" && item.kept) parts.push(`shortened to ${when(item.kept)}`);
  if (item.new.length > 0) parts.push(`${item.action === "shorten" ? "the rest" : "moves"} to ${item.new.map(when).join(" and ")}`);
  if (item.order_relaxed) parts.push("after the next step has started");
  if (item.unplaced_minutes > 0) parts.push(`${item.unplaced_minutes} min found no free time before the deadline`);
  return parts.join("; ") || "No free time found, so it stays where it is.";
}

export function ReplanCard({ change, busy, onApprove, onReject, onUndo, onClose }: Props) {
  const moving = change.items.filter((i) => i.action !== "keep");
  const relaxed = change.items.some((i) => i.order_relaxed);
  return (
    <section
      aria-label="Re-plan"
      aria-live="polite"
      className="flex flex-col gap-3 rounded-2xl border border-border bg-surface p-4 shadow-sm"
    >
      <header className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs uppercase tracking-wide text-muted">{change.reason}</p>
          <h2 className="text-lg font-semibold">
            {change.status === "applied"
              ? `Moved ${moving.length} session${moving.length === 1 ? "" : "s"}`
              : change.status === "undone"
                ? "Put back as it was"
                : moving.length === 0
                  ? "Nothing needs to move"
                  : `${moving.length} session${moving.length === 1 ? "" : "s"} to move`}
          </h2>
        </div>
        <button onClick={onClose} aria-label="Close" className="grid h-11 w-11 place-items-center rounded-xl text-muted hover:bg-routine">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
            <path d="M6 6l12 12M18 6L6 18" />
          </svg>
        </button>
      </header>

      <ul className="flex flex-col gap-2">
        {change.items.map((item) => (
          <li key={item.session_id} className="rounded-xl bg-accent-soft px-3 py-2 text-sm text-accent-ink">
            <p className="font-medium">{item.title}</p>
            <p>
              <span className="line-through opacity-70">{when(item.before)}</span>
            </p>
            <p>{describe(item)}</p>
          </li>
        ))}
      </ul>

      {change.fits ? (
        <p className="rounded-lg bg-success-soft px-3 py-2 text-sm text-success-ink">
          {relaxed
            ? "Still on track. Your week was full, so one piece now comes a little after the next step starts."
            : "Order kept · still on track."}
        </p>
      ) : (
        <p className="rounded-lg bg-care px-3 py-2 text-sm text-care-ink">
          {change.leftover_minutes} min don't fit before the deadline. You could free up more time in Settings or
          move things by hand.
        </p>
      )}

      {change.status === "proposed" && (
        <>
          <div className="flex flex-wrap gap-2">
            <button
              onClick={onApprove}
              disabled={busy}
              className="min-h-11 flex-1 rounded-xl bg-accent px-4 font-medium text-white disabled:opacity-60"
            >
              Move them
            </button>
            <button
              onClick={onReject}
              disabled={busy}
              className="min-h-11 flex-1 rounded-xl border border-border bg-surface px-4 font-medium disabled:opacity-60"
            >
              Choose times
            </button>
          </div>
          <p className="text-xs text-muted">You can undo this in one tap.</p>
        </>
      )}
      {change.status === "applied" && moving.length > 0 && (
        <button
          onClick={onUndo}
          disabled={busy}
          className="min-h-11 rounded-xl border border-border bg-surface px-4 font-medium disabled:opacity-60"
        >
          Undo
        </button>
      )}
      {change.status === "rejected" && (
        <p className="text-sm text-muted">Nothing moved. Drag the sessions where you want them on the calendar.</p>
      )}
    </section>
  );
}
