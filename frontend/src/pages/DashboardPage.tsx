// DashboardPage.tsx — Insights (design V2Insights): "This week in one line" with "Preview a fix for next
// week", four KPI cards, Plan vs actual (deviation chart per plan with forecast and fix), life balance per
// area, "Am I on track?", the 12-week consistency heatmap with streak, the next-30-days deadlines and
// "Ask about your progress" (Insights agent). Detailed burndown and step charts live on each plan's page.
// Called by: App.tsx (route /insights).  Calls: hooks/useProgress.ts, hooks/usePilotData.ts,
// components/insights/*, components/progress/AskProgress.tsx, utils/insights.ts.
// Tested in: pages/DashboardPage.test.tsx.
// Every number comes from the backend (SQL + skills/progress.py + skills/life_areas.py). Each card sits in
// its own ErrorBoundary: one bad chart never blanks the page.
import { useMemo, useState, type ReactNode } from "react";
import { Link } from "react-router";
import { ReplanCard } from "../components/calendar/ReplanCard";
import { useAreaName } from "../components/common/AreaTag";
import { ErrorBoundary } from "../components/common/ErrorBoundary";
import { PageHeader } from "../components/common/PageHeader";
import { PageSkeleton } from "../components/common/Skeleton";
import { DeviationChart } from "../components/insights/DeviationChart";
import { Deadlines, Heatmap, KpiCards, LifeBalance, OnTrack } from "../components/insights/InsightsParts";
import { AskProgress } from "../components/progress/AskProgress";
import { INSIGHTS, newPlanPath } from "../content/pages";
import { usePlanChangeAction } from "../hooks/usePilotData";
import { useBalanceFix, useProgress } from "../hooks/useProgress";
import type { PlanChange } from "../types/api";
import { kpis, weekLine } from "../utils/insights";

function Card({ name, children }: { name: string; children: ReactNode }) {
  return (
    <ErrorBoundary
      fallback={
        <section aria-label={name} className="rounded-2xl border border-border bg-surface p-4">
          <h2 className="font-semibold">{name}</h2>
          <p role="alert" className="mt-2 rounded-lg bg-care px-3 py-2 text-sm text-care-ink">
            This part couldn't load.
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
  const name = useAreaName();
  const today = useMemo(() => new Date(), []);
  const data = progress.data;
  const goals = data?.goals ?? [];

  return (
    <div className="mx-auto flex max-w-[1200px] flex-col gap-5">
      <PageHeader title={INSIGHTS.title} hint="Am I on track, and is my week balanced? Honest answers from your own plans and calendar." />

      {progress.isPending && <PageSkeleton />}
      {progress.error && (
        <p role="alert" className="rounded-xl bg-care px-3 py-2 text-sm text-care-ink">
          Your insights couldn't load. Please refresh.
        </p>
      )}

      {data && goals.length === 0 && (
        <div className="rounded-2xl border border-border bg-surface p-5">
          <p className="font-medium">No plans yet.</p>
          <p className="mt-1 text-sm text-muted">Once a plan is in your calendar, your progress and balance show here.</p>
          <Link to={newPlanPath()} className="mt-3 inline-flex min-h-11 items-center rounded-xl bg-accent px-4 font-medium text-white no-underline">
            Plan a goal
          </Link>
        </div>
      )}

      {data && goals.length > 0 && (
        <>
          <WeekLine text={weekLine(data, name)} canFix={!!data.balance?.can_fix} />
          <Card name="This week in numbers">
            <KpiCards items={kpis(data)} />
          </Card>
          <Card name="Plan vs actual">
            <DeviationChart goals={goals} />
          </Card>
          <div className="grid grid-cols-[minmax(0,1fr)] gap-4 lg:grid-cols-2">
            <Card name="Life balance">
              <LifeBalance areas={data.areas ?? []} />
            </Card>
            <Card name="Am I on track?">
              <OnTrack goals={goals} />
            </Card>
          </div>
          <div className="grid grid-cols-[minmax(0,1fr)] gap-4 lg:grid-cols-2">
            <Card name="Consistency">
              <Heatmap days={data.days ?? []} streak={data.streak ?? 0} />
            </Card>
            <Card name="Coming up">
              <Deadlines goals={goals} today={today} />
            </Card>
          </div>
        </>
      )}

      <AskProgress />
    </div>
  );
}

function WeekLine({ text, canFix }: { text: string; canFix: boolean }) {
  const fix = useBalanceFix();
  const act = usePlanChangeAction();
  const [change, setChange] = useState<PlanChange | null>(null);
  const [nothing, setNothing] = useState(false);
  const run = (action: "approve" | "reject" | "undo") =>
    change && act.mutate({ id: change.id, action }, { onSuccess: (c) => setChange(action === "reject" ? null : c) });
  return (
    <section aria-labelledby="line-h" className="aim-up flex flex-col gap-3 rounded-2xl bg-ink p-5 text-white">
      <h2 id="line-h" className="text-xs font-semibold tracking-wider text-white/70">
        THIS WEEK IN ONE LINE
      </h2>
      <p className="font-display text-lg leading-snug">{text}</p>
      {canFix && !change && (
        <button
          type="button"
          disabled={fix.isPending}
          onClick={() => fix.mutate(undefined, { onSuccess: (c) => (c ? setChange(c) : setNothing(true)) })}
          className="min-h-11 self-start rounded-xl bg-white px-4 text-sm font-semibold text-ink disabled:opacity-60"
        >
          {fix.isPending ? "Working it out…" : "Preview a fix for next week"}
        </button>
      )}
      {nothing && <p className="text-sm text-white/80">No free time found to move the missed work into.</p>}
      {fix.isError && <p role="alert" className="text-sm text-white">That didn't work. Please try again.</p>}
      {change && (
        <div className="text-ink">
          <ReplanCard change={change} busy={act.isPending} onApprove={() => run("approve")} onReject={() => run("reject")} onUndo={() => run("undo")} onClose={() => setChange(null)} />
        </div>
      )}
    </section>
  );
}
