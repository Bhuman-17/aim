// GoalsPage.tsx — Plans (design V2Plans): every goal as a card grouped by life area, with filter chips
// (All / Office / Learning / …), each card showing area tag, pace, title, when, a progress bar and the next
// session. Below: Conversations (all chats, with or without a plan) and "Add a goal by hand" (folded away).
// Numbers (percent, pace, next session) come from GET /progress (backend skills), never computed here.
// Called by: App.tsx (route /plans).  Calls: hooks/usePilotData.ts, hooks/useProgress.ts, content/areas.ts,
// components/common/AreaTag.tsx, components/plans/ChatList.tsx, goalText.ts.
// Tested in: pages/GoalsPage.test.tsx, e2e/navigation.spec.ts.
import { useMemo, useState, type FormEvent } from "react";
import { Link } from "react-router";
import { AreaTag, useAreaName } from "../components/common/AreaTag";
import { EmptyState } from "../components/common/EmptyState";
import { PageHeader } from "../components/common/PageHeader";
import { ListSkeleton } from "../components/common/Skeleton";
import { ChatList } from "../components/plans/ChatList";
import { AREA_COLOURS, AREAS, sentenceCase } from "../content/areas";
import { PLANS, newPlanPath } from "../content/pages";
import { useCreateGoal, useGoals } from "../hooks/usePilotData";
import { useProgress } from "../hooks/useProgress";
import type { Area, Goal, GoalProgress, GoalType, Importance, Pace, Priority } from "../types/api";
import { formatDay, formatTime } from "../utils/time";
import { STATUS_TEXT, statusTone } from "./goalText";

const GOAL_TYPES: GoalType[] = ["study", "project", "work", "trip", "personal"];
const field = "min-h-11 rounded-xl border border-border bg-surface px-3";

const PACE: Record<Pace, { text: string; tone: string }> = {
  on_track: { text: "On track", tone: "bg-success-soft text-success-ink" },
  ahead: { text: "Ahead", tone: "bg-success-soft text-success-ink" },
  behind: { text: "Slightly behind", tone: "bg-care text-care-ink" },
  not_started: { text: "Not started", tone: "bg-routine text-muted" },
  done: { text: "Done", tone: "bg-success-soft text-success-ink" },
};

export function GoalsPage() {
  const goals = useGoals();
  const progress = useProgress();
  const areaName = useAreaName();
  const [filter, setFilter] = useState<Area | "all">("all");

  const byGoal = useMemo(() => new Map((progress.data?.goals ?? []).map((g) => [g.goal_id, g])), [progress.data]);
  const live = (goals.data ?? []).filter((g) => g.status !== "archived");
  const used = AREAS.filter((a) => live.some((g) => (g.area ?? "personal") === a));
  const shown = live.filter((g) => filter === "all" || (g.area ?? "personal") === filter);

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title={PLANS.title}
        hint="Everything you're working towards, grouped by area. Each plan keeps its steps, conversation and files together."
        actions={
          <Link to={newPlanPath()} className="inline-flex min-h-11 items-center rounded-full bg-accent px-4 text-sm font-medium text-white no-underline">
            + New plan
          </Link>
        }
      />

      {live.length > 0 && (
        <div role="group" aria-label="Show plans for" className="flex flex-wrap gap-2">
          <Chip pressed={filter === "all"} onClick={() => setFilter("all")}>
            All · {live.length}
          </Chip>
          {used.map((area) => (
            <Chip key={area} pressed={filter === area} onClick={() => setFilter(area)} dot={AREA_COLOURS[area].main}>
              {areaName(area)} · {live.filter((g) => (g.area ?? "personal") === area).length}
            </Chip>
          ))}
        </div>
      )}

      {goals.isPending && <ListSkeleton rows={3} />}
      {goals.error && <p role="alert" className="rounded-xl bg-care px-3 py-2 text-sm text-care-ink">Couldn't load your plans. Please refresh.</p>}
      {goals.data && live.length === 0 && (
        <EmptyState title="No plans yet" action={{ to: newPlanPath(), label: "Tell AIm a goal" }} animated>
          Tell AIm a goal in your own words (an exam, a trip, a 5K) and it builds the plan with you.
        </EmptyState>
      )}

      {shown.length > 0 && (
        <ul className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {shown.map((goal) => (
            <li key={goal.id}>
              <PlanCard goal={goal} progress={byGoal.get(goal.id)} />
            </li>
          ))}
        </ul>
      )}

      <ChatList />

      <AddByHand />
    </div>
  );
}

function Chip({ pressed, onClick, dot, children }: { pressed: boolean; onClick: () => void; dot?: string; children: React.ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      onClick={onClick}
      className={`inline-flex min-h-11 items-center gap-2 rounded-full border px-4 text-sm font-medium ${
        pressed ? "border-ink bg-ink text-white" : "border-border bg-surface text-ink hover:border-accent"
      }`}
    >
      {dot && <span aria-hidden className="size-2 rounded-full" style={{ background: dot }} />}
      {children}
    </button>
  );
}

function PlanCard({ goal, progress }: { goal: Goal; progress?: GoalProgress }) {
  const colour = AREA_COLOURS[goal.area ?? "personal"].main;
  const pace = progress && goal.status === "planned" ? PACE[progress.pace] : null;
  const percent = progress ? Math.round(progress.percent) : 0;
  return (
    <Link
      to={`/plans/${goal.id}`}
      data-testid="plan-card"
      className="flex h-full flex-col gap-3 rounded-2xl border border-border bg-surface p-4 text-ink no-underline hover:border-accent focus-visible:border-accent"
    >
      <span className="flex flex-wrap items-center justify-between gap-2">
        <AreaTag area={goal.area} />
        {pace ? (
          <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${pace.tone}`}>{pace.text}</span>
        ) : (
          <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${statusTone(goal.status)}`}>{STATUS_TEXT[goal.status]}</span>
        )}
      </span>
      <span className="font-semibold break-words">{goal.title}</span>
      <span className="text-sm text-muted">{goal.domain ? `${sentenceCase(goal.domain)} · ` : ""}by {formatDay(goal.deadline)}</span>
      {progress && (
        <span className="flex flex-col gap-1">
          <span className="flex justify-between text-xs text-muted">
            <span>{percent}% done</span>
            <span>{progress.sessions_left} sessions left</span>
          </span>
          <span className="h-1.5 overflow-hidden rounded-full bg-routine" aria-hidden>
            <span className="block h-full rounded-full" style={{ width: `${Math.min(100, percent)}%`, background: colour }} />
          </span>
        </span>
      )}
      {progress?.next_session && (
        <span className="text-sm">
          <span className="text-muted">Next: </span>
          {formatDay(progress.next_session)}, {formatTime(progress.next_session)}
        </span>
      )}
    </Link>
  );
}

function AddByHand() {
  const createGoal = useCreateGoal();
  const [title, setTitle] = useState("");
  const [goalType, setGoalType] = useState<GoalType>("project");
  const [deadline, setDeadline] = useState("");
  const [priority, setPriority] = useState<Priority>("medium");
  const [importance, setImportance] = useState<Importance>("normal");

  const submit = (e: FormEvent) => {
    e.preventDefault();
    createGoal.mutate(
      { title, goal_type: goalType, deadline: new Date(`${deadline}T23:59`).toISOString(), priority, importance },
      { onSuccess: () => setTitle("") },
    );
  };

  return (
    <details className="rounded-2xl border border-border bg-surface p-4">
      <summary className="min-h-11 cursor-pointer content-center font-medium">Add a goal by hand (no plan)</summary>
      <form onSubmit={submit} className="mt-3 grid gap-2 sm:grid-cols-2">
        <label className="flex flex-col gap-1 text-sm sm:col-span-2">
          Goal
          <input required minLength={3} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Build an agentic RAG project" className={field} />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          Kind
          <select value={goalType} onChange={(e) => setGoalType(e.target.value as GoalType)} className={field}>
            {GOAL_TYPES.map((t) => <option key={t}>{t}</option>)}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm">
          Deadline
          <input required type="date" value={deadline} onChange={(e) => setDeadline(e.target.value)} className={field} />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          Priority
          <select value={priority} onChange={(e) => setPriority(e.target.value as Priority)} className={field}>
            <option>low</option><option>medium</option><option>high</option>
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm">
          Importance
          <select value={importance} onChange={(e) => setImportance(e.target.value as Importance)} className={field}>
            <option>flexible</option><option>normal</option><option>critical</option>
          </select>
        </label>
        <button className="min-h-11 rounded-xl bg-accent px-4 font-medium text-white disabled:opacity-60 sm:col-span-2" disabled={createGoal.isPending}>
          Add goal
        </button>
        {createGoal.error && <p className="rounded-xl bg-care px-3 py-2 text-sm text-care-ink sm:col-span-2">{createGoal.error.message}</p>}
      </form>
    </details>
  );
}
