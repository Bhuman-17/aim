// DashboardPage.tsx — Progress: per goal the headline cards, work left vs ideal (burndown), planned vs
// done per week, and step progress; plus "Ask about your progress" (Insights agent).
// Called by: App.tsx (route /dashboard, tab "Progress").  Calls: hooks/useProgress.ts, components/progress/*.
// Tested in: pages/DashboardPage.test.tsx.
// Every number comes from the backend (SQL + skills/progress.py). Each chart sits in its own ErrorBoundary
// (ChartFrame) with a "Show as table" view. Phones: one column; laptops: charts side by side.
import { PageHeader } from "../components/common/PageHeader";
import { INSIGHTS } from "../content/pages";
import { useState, type ReactNode } from "react";
import { Link } from "react-router";
import { ErrorBoundary } from "../components/common/ErrorBoundary";
import { AskProgress } from "../components/progress/AskProgress";
import { BurndownChart } from "../components/progress/BurndownChart";
import { PlannedActualChart } from "../components/progress/PlannedActualChart";
import { ProgressCards } from "../components/progress/ProgressCards";
import { StepProgressList } from "../components/progress/StepProgressList";
import { useProgress } from "../hooks/useProgress";

/** Each chart gets its own boundary: one bad chart never blanks the page (the FinDoc lesson). */
function Chart({ name, children }: { name: string; children: ReactNode }) {
  return (
    <ErrorBoundary
      fallback={
        <section aria-label={name} className="rounded-2xl border border-border bg-surface p-4">
          <h2 className="font-semibold">{name}</h2>
          <p role="alert" className="mt-2 rounded-lg bg-care px-3 py-2 text-sm text-care-ink">
            This chart couldn't load.
          </p>
        </section>
      }
    >
      {children}
    </ErrorBoundary>
  );
}

export function DashboardPage() {
  const progress = useProgress();
  const [chosen, setChosen] = useState<string | null>(null);
  const goals = progress.data?.goals ?? [];
  const goal = goals.find((g) => g.goal_id === chosen) ?? goals[0];

  return (
    <div className="mx-auto flex max-w-[1200px] flex-col gap-4">
      <PageHeader title={INSIGHTS.title} hint="Am I on track? Plan vs actual for every plan, and where your time goes." />

      {progress.isLoading && <p className="text-muted">Loading…</p>}
      {progress.error && (
        <p role="alert" className="rounded-xl bg-care px-3 py-2 text-sm text-care-ink">
          {progress.error.message}
        </p>
      )}

      {progress.isSuccess && goals.length === 0 && (
        <div className="rounded-2xl border border-border bg-surface p-5">
          <p className="font-medium">No plans yet.</p>
          <p className="mt-1 text-sm text-muted">Once a plan is in your calendar, your progress shows here.</p>
          <Link to="/plans/new" className="mt-3 inline-flex min-h-11 items-center rounded-xl bg-accent px-4 font-medium text-white">
            Plan a goal
          </Link>
        </div>
      )}

      {goals.length > 1 && (
        <div role="tablist" aria-label="Goals" className="flex gap-2 overflow-x-auto pb-1">
          {goals.map((g) => (
            <button
              key={g.goal_id}
              role="tab"
              aria-selected={g.goal_id === goal?.goal_id}
              onClick={() => setChosen(g.goal_id)}
              className={`min-h-11 max-w-[16rem] shrink-0 truncate rounded-full border px-4 text-sm ${
                g.goal_id === goal?.goal_id ? "border-accent bg-accent text-white" : "border-border bg-surface"
              }`}
            >
              {g.title}
            </button>
          ))}
        </div>
      )}

      {goal && (
        <>
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="font-display text-xl font-semibold">{goal.title}</h2>
            <Link to={`/plans/${goal.goal_id}`} className="inline-flex min-h-11 items-center text-sm font-medium text-accent-ink underline">
              Open the goal
            </Link>
          </div>
          <Chart name="Progress cards">
            <ProgressCards goal={goal} />
          </Chart>
          <div className="grid gap-4 lg:grid-cols-2">
            <Chart key={`burn-${goal.goal_id}`} name="Work left">
              <BurndownChart points={goal.burndown} />
            </Chart>
            <Chart key={`weeks-${goal.goal_id}`} name="Planned vs done">
              <PlannedActualChart weeks={goal.weeks} />
            </Chart>
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <Chart key={`steps-${goal.goal_id}`} name="Steps">
              <StepProgressList steps={goal.steps} />
            </Chart>
            {goals.length > 1 && (
              <Chart name="All goals">
                <PlannedActualChart weeks={progress.data?.weeks ?? []} title="All goals" subtitle="Planned vs done, hours per week" />
              </Chart>
            )}
          </div>
        </>
      )}

      <AskProgress />
    </div>
  );
}
