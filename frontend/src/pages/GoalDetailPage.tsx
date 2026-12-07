// GoalDetailPage.tsx — One goal, read-only: what it is, how far along it is, its steps and its next sessions.
// Nothing here changes data: sessions are moved or marked on the Calendar, plans are made in the Chat.
// Called by: App.tsx (route /goals/:goalId), reached from a goal on GoalsPage.
// Calls: hooks/usePilotData.ts (GET /goals/{id}, GET /calendar), hooks/useProgress.ts (GET /progress),
//        components/progress/ProgressCards + StepProgressList (the same cards as the Progress screen).
// Tested in: pages/GoalDetailPage.test.tsx.
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../api/apiClient";
import { ErrorBoundary } from "../components/common/ErrorBoundary";
import { ProgressCards } from "../components/progress/ProgressCards";
import { StepProgressList } from "../components/progress/StepProgressList";
import { minutesText } from "../components/progress/format";
import { useCalendarRange, useGoal } from "../hooks/usePilotData";
import { useProgress } from "../hooks/useProgress";
import type { CalendarItem } from "../types/api";
import { addDays, formatDay, formatTime } from "../utils/time";
import { SHAPE_TEXT, STATUS_TEXT, statusTone } from "./goalText";

/** How far ahead "upcoming sessions" looks, and how many it lists. */
export const UPCOMING_DAYS = 28;
export const UPCOMING_MAX = 10;

const card = "rounded-2xl border border-border bg-surface p-4";

export function GoalDetailPage() {
  const { goalId = "" } = useParams();
  const goal = useGoal(goalId);
  const progress = useProgress();
  // Fixed once per visit, so the calendar query key doesn't change on every render.
  const [range] = useState(() => ({ start: new Date(), end: addDays(new Date(), UPCOMING_DAYS) }));
  const { items } = useCalendarRange(range.start, range.end);

  if (goal.error) {
    const missing = goal.error instanceof ApiError && (goal.error.status === 404 || goal.error.status === 403);
    return (
      <div className="mx-auto flex max-w-3xl flex-col gap-4">
        <BackLink />
        <p className="rounded-xl bg-care px-3 py-2 text-sm text-care-ink">
          {missing ? "This goal doesn't exist or isn't yours." : "Couldn't load this goal. Please refresh."}
        </p>
      </div>
    );
  }
  if (!goal.data) {
    return (
      <p role="status" className="text-muted">
        Loading…
      </p>
    );
  }

  const g = goal.data;
  const goalProgress = progress.data?.goals.find((p) => p.goal_id === g.id);
  const upcoming = (items.data ?? [])
    .filter((i) => i.item_type === "work_session" && i.goal_id === g.id && i.status === "planned")
    .filter((i) => new Date(i.ends_at) > range.start)
    .slice(0, UPCOMING_MAX);

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-4">
      <BackLink />
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-2xl font-semibold break-words">{g.title}</h1>
          <p className="text-sm text-muted">
            {[g.domain, SHAPE_TEXT[g.plan_shape], `due ${formatDay(g.deadline)}`].filter(Boolean).join(" · ")}
          </p>
        </div>
        <span className={`shrink-0 rounded-full px-3 py-1 text-xs font-medium ${statusTone(g.status)}`}>
          {STATUS_TEXT[g.status]}
        </span>
      </header>

      {progress.isPending && (
        <p role="status" className="text-muted">
          Loading progress…
        </p>
      )}
      {progress.error && (
        <p className="rounded-xl bg-care px-3 py-2 text-sm text-care-ink">Couldn't load the progress. Please refresh.</p>
      )}
      {progress.data && !goalProgress && (
        <p className={`${card} text-muted`}>
          No plan yet, so there is nothing to track.{" "}
          <Link to="/chat" className="font-medium text-accent-ink underline">
            Plan it in the Chat
          </Link>
          .
        </p>
      )}
      {goalProgress && (
        <>
          <ErrorBoundary>
            <ProgressCards goal={goalProgress} />
          </ErrorBoundary>
          {goalProgress.steps.length > 0 && (
            <ErrorBoundary>
              <StepProgressList steps={goalProgress.steps} />
            </ErrorBoundary>
          )}
        </>
      )}

      <section aria-labelledby="upcoming-title" className={card}>
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 id="upcoming-title" className="font-semibold">
            Upcoming sessions
          </h2>
          <Link to="/calendar" className="inline-flex min-h-11 items-center text-sm font-medium text-accent-ink underline">
            Open the calendar
          </Link>
        </div>
        {items.error && <p className="text-sm text-care-ink">Couldn't load your sessions. Please refresh.</p>}
        {items.isPending && (
          <p role="status" className="text-sm text-muted">
            Loading…
          </p>
        )}
        {items.data && upcoming.length === 0 && (
          <p className="text-sm text-muted">No sessions booked in the next {UPCOMING_DAYS} days.</p>
        )}
        {upcoming.length > 0 && (
          <ul className="mt-2 flex flex-col divide-y divide-border">
            {upcoming.map((s) => (
              <SessionRow key={`${s.id}-${s.starts_at}`} session={s} />
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

function SessionRow({ session }: { session: CalendarItem }) {
  const minutes = (new Date(session.ends_at).getTime() - new Date(session.starts_at).getTime()) / 60000;
  return (
    <li className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 py-2 text-sm">
      <span className="min-w-0 break-words">{session.title}</span>
      <span className="shrink-0 tabular-nums text-muted">
        {formatDay(session.starts_at)}, {formatTime(session.starts_at)} · {minutesText(minutes)}
      </span>
    </li>
  );
}

function BackLink() {
  return (
    <Link to="/goals" className="inline-flex min-h-11 w-fit items-center gap-1 text-sm font-medium text-accent-ink">
      <span aria-hidden="true">←</span> All goals
    </Link>
  );
}
