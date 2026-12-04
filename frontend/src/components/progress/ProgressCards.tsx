// ProgressCards.tsx — The headline numbers for one goal: % done, time done / left, pace, next session.
// Called by: pages/DashboardPage.tsx.  Tested in: pages/DashboardPage.test.tsx.
// Pace always shows an icon AND a word (never colour alone).
import type { GoalProgress, Pace } from "../../types/api";
import { minutesText } from "./format";

const PACE: Record<Pace, { label: string; tone: string; icon: string }> = {
  not_started: { label: "Not started", tone: "bg-routine text-ink", icon: "M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18m0 4v5l3 2" },
  on_track: { label: "On track", tone: "bg-success-soft text-success-ink", icon: "m5 12 5 5L20 7" },
  ahead: { label: "Ahead", tone: "bg-success-soft text-success-ink", icon: "M5 12h14m-6-6 6 6-6 6" },
  behind: { label: "Behind", tone: "bg-care text-care-ink", icon: "M12 8v5m0 3h.01" },
  done: { label: "Done", tone: "bg-success-soft text-success-ink", icon: "m5 12 5 5L20 7" },
};

function Tile({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-2xl border border-border bg-surface p-4">
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-1 font-display text-2xl font-semibold tabular-nums">{value}</p>
      {hint && <p className="text-xs text-muted">{hint}</p>}
    </div>
  );
}

export function ProgressCards({ goal }: { goal: GoalProgress }) {
  const pace = PACE[goal.pace];
  const next = goal.next_session ? new Date(goal.next_session) : null;
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className={`inline-flex min-h-8 items-center gap-1 rounded-full px-3 text-sm font-medium ${pace.tone}`}>
          <svg aria-hidden="true" viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
            <path d={pace.icon} />
          </svg>
          {pace.label}
        </span>
        <span className="text-sm text-muted">
          Due {new Date(goal.deadline).toLocaleDateString(undefined, { day: "numeric", month: "short" })}
        </span>
      </div>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Tile label="Done" value={`${goal.percent}%`} hint={`of ${minutesText(goal.total_minutes)}`} />
        <Tile label="Time done" value={minutesText(goal.done_minutes)} hint={`${goal.sessions_done} sessions`} />
        <Tile label="Time left" value={minutesText(goal.left_minutes)} hint={`${goal.sessions_left} sessions booked`} />
        <Tile
          label="Next session"
          value={next ? next.toLocaleDateString(undefined, { day: "numeric", month: "short" }) : "–"}
          hint={
            next
              ? `${next.toLocaleDateString(undefined, { weekday: "short" })} ${next.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })}`
              : "Nothing booked"
          }
        />
      </div>
      {goal.sessions_missed > 0 && (
        <p className="text-sm text-muted">
          {goal.sessions_missed} missed {goal.sessions_missed === 1 ? "session was" : "sessions were"} booked again.
        </p>
      )}
    </div>
  );
}
