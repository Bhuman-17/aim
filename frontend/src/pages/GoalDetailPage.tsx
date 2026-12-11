// GoalDetailPage.tsx — One plan, in tabs (design V2PlanDetail): Overview / Conversation / Files / Changes
// (?tab=, components/plan/PlanTabs.tsx). Overview: Edit plan · Make it cheaper (asks the plan's chat) ·
// Download PDF · .ics, then for a trip its map, weather and money (components/plan/TripPanel), a completion ring, plan vs actual (components/insights/DeviationChart), its steps with their
// sources, the saved "Book and do" links and budget, its next sessions, how much AIm may do on its own, and "Add to my phone's calendar" (.ics,
// with a reminder before each session). Sessions are moved or marked on the Calendar; plans are made
// in the Chat. "Download PDF" opens the browser's print window (Save as PDF) with the print styles in
// styles/index.css: no app chrome, links written out, the AI-generated line on the page (no WeasyPrint).
// "Change this plan" (components/goals/PlanEditor): edit steps, deadline, hours, budget with preview/approve/undo.
// Called by: App.tsx (route /goals/:goalId), reached from any goal card (Goals, Home, Progress).
// Calls: hooks/usePilotData.ts (GET /goals/{id}, /goals/{id}/steps, /calendar, PATCH preferences),
//        hooks/useProgress.ts (GET /progress), api/pilotApi.ts (GET /goals/{id}/export.ics),
//        components/progress/ProgressCards + StepProgressList + BurndownChart, components/chat/BookAndBudget.
// Tested in: pages/GoalDetailPage.test.tsx.
import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { DeviationChart } from "../components/insights/DeviationChart";
import { PlanChanges, PlanConversation, PlanFiles } from "../components/plan/PlanTabs";
import { TripPanel } from "../components/plan/TripPanel";
import { ApiError } from "../api/apiClient";
import { ErrorBoundary } from "../components/common/ErrorBoundary";
import { goalsApi } from "../api/pilotApi";
import { BookLinks, BudgetSplit } from "../components/chat/BookAndBudget";
import { AreaPicker } from "../components/goals/AreaPicker";
import { PlanEditor } from "../components/goals/PlanEditor";
import { ProgressCards } from "../components/progress/ProgressCards";
import { StepProgressList } from "../components/progress/StepProgressList";
import { minutesText } from "../components/progress/format";
import { AUTONOMY } from "../content/autonomy";
import { PLAN_PREVIEW_LINE } from "../content/disclaimers";
import { useCalendarRange, useChats, useGoal, useGoalSteps, useMe, useUpdatePreferences } from "../hooks/usePilotData";
import { useProgress } from "../hooks/useProgress";
import type { CalendarItem, Goal, GoalStep } from "../types/api";
import { addDays, formatDay, formatTime } from "../utils/time";
import { SHAPE_TEXT, STATUS_TEXT, statusTone } from "./goalText";

/** How far ahead "upcoming sessions" looks, and how many it lists. */
export const UPCOMING_DAYS = 28;
export const UPCOMING_MAX = 10;

const TABS = ["Overview", "Conversation", "Files", "Changes"] as const;
type Tab = (typeof TABS)[number];

const card = "rounded-2xl border border-border bg-surface p-4";

export function GoalDetailPage() {
  const { goalId = "" } = useParams();
  const goal = useGoal(goalId);
  const progress = useProgress();
  // Fixed once per visit, so the calendar query key doesn't change on every render.
  const [range] = useState(() => ({ start: new Date(), end: addDays(new Date(), UPCOMING_DAYS) }));
  const { items } = useCalendarRange(range.start, range.end);
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const chats = useChats();
  const tab = TABS.find((t) => t === params.get("tab")) ?? "Overview";
  const pick = (t: Tab) => setParams(t === "Overview" ? {} : { tab: t }, { replace: true });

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
          {g.area && <AreaPicker goalId={g.id} area={g.area} />}
        </div>
        <div className="flex shrink-0 items-center gap-3">
          {goalProgress && <CompletionRing percent={goalProgress.percent} />}
          <span className={`rounded-full px-3 py-1 text-xs font-medium ${statusTone(g.status)}`}>
            {STATUS_TEXT[g.status]}
          </span>
        </div>
      </header>

      <div role="tablist" aria-label="Plan" className="aim-no-print flex gap-1 overflow-x-auto rounded-xl bg-routine p-1">
        {TABS.map((t) => (
          <button
            key={t}
            role="tab"
            id={`tab-${t}`}
            aria-selected={tab === t}
            aria-controls={`panel-${t}`}
            onClick={() => pick(t)}
            className={`min-h-11 flex-1 rounded-lg px-3 text-sm whitespace-nowrap ${tab === t ? "bg-surface font-semibold text-ink shadow-sm" : "text-ink-soft"}`}
          >
            {t}
          </button>
        ))}
      </div>

      {tab === "Conversation" && (
        <div role="tabpanel" id="panel-Conversation" aria-labelledby="tab-Conversation">
          <ErrorBoundary>
            <PlanConversation goal={g} />
          </ErrorBoundary>
        </div>
      )}
      {tab === "Files" && (
        <div role="tabpanel" id="panel-Files" aria-labelledby="tab-Files">
          <ErrorBoundary>
            <PlanFiles goalId={g.id} />
          </ErrorBoundary>
        </div>
      )}
      {tab === "Changes" && (
        <div role="tabpanel" id="panel-Changes" aria-labelledby="tab-Changes">
          <ErrorBoundary>
            <PlanChanges goal={g} />
          </ErrorBoundary>
        </div>
      )}

      {tab === "Overview" && (
      <div role="tabpanel" id="panel-Overview" aria-labelledby="tab-Overview" className="flex flex-col gap-4">
      {g.status === "planned" && (
        <div className="aim-no-print flex flex-wrap gap-2">
          <a href="#edit-plan" className="inline-flex min-h-11 items-center rounded-xl border border-border bg-surface px-4 text-sm font-semibold text-ink no-underline">
            Edit plan
          </a>
          {(g.budget?.lines.length ?? 0) > 0 && (
            <button
              type="button"
              onClick={() => {
                const thread = chats.data?.find((c) => c.goal_id === g.id)?.thread_id;
                navigate(thread ? `/plans/new?thread=${encodeURIComponent(thread)}` : `/plans/new?new=${Date.now()}`, {
                  state: { message: `Make my plan "${g.title}" cheaper: keep what matters most and lower the cost.` },
                });
              }}
              className="min-h-11 rounded-xl border border-border bg-surface px-4 text-sm font-semibold text-ink"
            >
              Make it cheaper
            </button>
          )}
          <button
            type="button"
            onClick={() => window.print()}
            title="Choose “Save as PDF” in the print window"
            className="min-h-11 rounded-xl border border-border bg-surface px-4 text-sm font-semibold text-ink"
          >
            Download PDF
          </button>
          <a href="#export-title" className="inline-flex min-h-11 items-center rounded-xl border border-border bg-surface px-4 text-sm font-semibold text-ink no-underline">
            Add to my calendar (.ics)
          </a>
        </div>
      )}

      {(g.plan_shape === "itinerary" || g.area === "travel") && (
        <ErrorBoundary>
          <TripPanel goalId={g.id} />
        </ErrorBoundary>
      )}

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
          <Link to="/plans/new" className="font-medium text-accent-ink underline">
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
          {goalProgress.burndown.length > 0 && (
            <ErrorBoundary>
              <DeviationChart goals={[goalProgress]} />
            </ErrorBoundary>
          )}
          {goalProgress.steps.length > 0 && (
            <ErrorBoundary>
              <StepProgressList steps={goalProgress.steps} />
            </ErrorBoundary>
          )}
        </>
      )}

      <ErrorBoundary>
        <PlanSteps goalId={g.id} />
      </ErrorBoundary>
      {g.status === "planned" && (
        <div id="edit-plan" className="scroll-mt-4">
          <ErrorBoundary>
            <EditSection goal={g} />
          </ErrorBoundary>
        </div>
      )}

      {((g.links?.length ?? 0) > 0 || (g.budget?.lines.length ?? 0) > 0) && (
        <div className={`${card} flex flex-col gap-4`}>
          <BookLinks links={g.links ?? []} heading="h2" />
          <BudgetSplit budget={g.budget} heading="h2" />
        </div>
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

      <ExportSection goalId={g.id} />
      <AutonomySection />
      </div>
      )}
      <p className="aim-print-only text-xs">
        {PLAN_PREVIEW_LINE} Printed from AIm on {formatDay(new Date().toISOString())}.
      </p>
    </div>
  );
}

/** Percent done as a ring; the number is also written inside, so it never relies on the drawing. */
export function CompletionRing({ percent }: { percent: number }) {
  const value = Math.max(0, Math.min(100, Math.floor(percent)));
  const r = 22;
  const length = 2 * Math.PI * r;
  return (
    <div className="relative h-14 w-14" role="img" aria-label={`${value}% done`}>
      <svg viewBox="0 0 56 56" className="h-14 w-14 -rotate-90" aria-hidden="true">
        <circle cx="28" cy="28" r={r} fill="none" stroke="var(--color-routine)" strokeWidth="6" />
        <circle
          cx="28"
          cy="28"
          r={r}
          fill="none"
          stroke="var(--color-accent)"
          strokeWidth="6"
          strokeLinecap="round"
          strokeDasharray={length}
          strokeDashoffset={length * (1 - value / 100)}
        />
      </svg>
      <span className="absolute inset-0 flex items-center justify-center text-xs font-semibold tabular-nums">{value}%</span>
    </div>
  );
}

const STEP_STATUS: Record<string, string> = { todo: "To do", in_progress: "In progress", done: "Done" };

function StepSource({ step }: { step: GoalStep }) {
  const ref = step.source_ref;
  if (ref?.kind === "url" && ref.url) {
    return (
      <a href={ref.url} target="_blank" rel="noreferrer noopener" className="inline-flex min-h-11 items-center text-accent-ink underline">
        Source{ref.title ? `: ${ref.title.slice(0, 50)}` : ""} ↗
      </a>
    );
  }
  if (ref?.kind === "document") return <span>Your notes{ref.page ? `, p. ${ref.page}` : ""}</span>;
  return <span className="text-care-ink">No source</span>;
}

function PlanSteps({ goalId }: { goalId: string }) {
  const steps = useGoalSteps(goalId);
  if (!steps.data || steps.data.length === 0) return null;
  return (
    <section aria-labelledby="plan-steps-title" className={card}>
      <h2 id="plan-steps-title" className="font-semibold">
        The plan, step by step
      </h2>
      <ol className="mt-2 flex flex-col divide-y divide-border">
        {steps.data.map((s) => (
          <li key={s.id} className="flex gap-3 py-2">
            <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-accent-soft text-xs font-semibold text-accent-ink">
              {s.position}
            </span>
            <div className="min-w-0 flex-1">
              <p className="break-words font-medium">{s.title}</p>
              {s.description && <p className="text-sm text-muted">{s.description}</p>}
              <p className="flex flex-wrap items-center gap-x-3 text-xs text-muted">
                <span>{minutesText(s.est_minutes)}</span>
                <span>{STEP_STATUS[s.status] ?? s.status}</span>
                <StepSource step={s} />
              </p>
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}

function EditSection({ goal }: { goal: Goal }) {
  const steps = useGoalSteps(goal.id);
  if (!steps.data || steps.data.length === 0) return null;
  return <PlanEditor goal={goal} steps={steps.data} />;
}

const REMINDERS = [
  { value: 0, label: "No reminder" },
  { value: 10, label: "10 min before" },
  { value: 15, label: "15 min before" },
  { value: 30, label: "30 min before" },
  { value: 60, label: "1 hour before" },
];

function ExportSection({ goalId }: { goalId: string }) {
  const [reminder, setReminder] = useState(15);
  const [state, setState] = useState<"idle" | "busy" | "error">("idle");

  const download = async () => {
    setState("busy");
    try {
      const blob = await goalsApi.exportIcs(goalId, reminder);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "aim-goal.ics";
      a.click();
      URL.revokeObjectURL(url);
      setState("idle");
    } catch {
      setState("error");
    }
  };

  return (
    <section aria-labelledby="export-title" className={`${card} aim-no-print`}>
      <h2 id="export-title" className="font-semibold">
        Reminders on your phone
      </h2>
      <p className="text-sm text-muted">
        Download your upcoming sessions as a calendar file (.ics) and open it on your phone or laptop. Importing it again updates
        the same events.
      </p>
      <div className="mt-3 flex flex-col gap-2 sm:flex-row sm:items-center">
        <label htmlFor="reminder" className="text-sm">
          Remind me
        </label>
        <select
          id="reminder"
          value={reminder}
          onChange={(e) => setReminder(Number(e.target.value))}
          className="min-h-11 rounded-xl border border-border bg-surface px-3"
        >
          {REMINDERS.map((r) => (
            <option key={r.value} value={r.value}>
              {r.label}
            </option>
          ))}
        </select>
        <button
          type="button"
          onClick={download}
          disabled={state === "busy"}
          className="min-h-11 rounded-xl bg-accent px-5 text-sm font-semibold text-white disabled:opacity-50"
        >
          {state === "busy" ? "Preparing…" : "Download .ics"}
        </button>
      </div>
      {state === "error" && (
        <p role="alert" className="mt-2 text-sm text-care-ink">
          The calendar file couldn't be made. Please try again.
        </p>
      )}
    </section>
  );
}

function AutonomySection() {
  const me = useMe();
  const update = useUpdatePreferences();
  const current = me.data?.preferences.autonomy ?? "copilot";
  return (
    <section aria-labelledby="autonomy-title" className={`${card} aim-no-print`}>
      <h2 id="autonomy-title" className="font-semibold">
        When plans change
      </h2>
      <p className="text-sm text-muted">How much AIm may do on its own. This applies to all your goals.</p>
      <fieldset className="mt-2 flex flex-col gap-2" disabled={!me.data || update.isPending}>
        <legend className="sr-only">How much AIm may do on its own</legend>
        {AUTONOMY.map((o) => (
          <label
            key={o.value}
            className={`flex min-h-11 cursor-pointer gap-3 rounded-xl border p-3 ${
              current === o.value ? "border-accent bg-accent-soft" : "border-border"
            }`}
          >
            <input
              type="radio"
              name="goal-autonomy"
              value={o.value}
              checked={current === o.value}
              onChange={() => update.mutate({ autonomy: o.value })}
            />
            <span>
              <span className="block text-sm font-medium">{o.label}</span>
              <span className="block text-xs text-muted">{o.hint}</span>
            </span>
          </label>
        ))}
      </fieldset>
      {update.isError && (
        <p role="alert" className="mt-2 text-sm text-care-ink">
          Couldn't save. Please try again.
        </p>
      )}
    </section>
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
    <Link to="/plans" className="aim-no-print inline-flex min-h-11 w-fit items-center gap-1 text-sm font-medium text-accent-ink">
      <span aria-hidden="true">←</span> All goals
    </Link>
  );
}
