// GoalsPage.tsx — Your goals: domain, plan shape, deadline and status; "Plan a new goal" opens the Chat.
// A goal can still be added by hand (folded away), without a plan (priority score comes from the backend skill).
// Called by: App.tsx (route /goals).  Calls: hooks/usePilotData.ts.  Tested in: by hand at 390 / 1280 px.
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useCreateGoal, useGoals } from "../hooks/usePilotData";
import type { Goal, GoalType, Importance, Priority } from "../types/api";
import { formatDay } from "../utils/time";

const GOAL_TYPES: GoalType[] = ["study", "project", "work", "trip", "personal"];
const SHAPE_TEXT: Record<Goal["plan_shape"], string> = {
  effort: "Hours before a deadline",
  countdown: "Countdown to a date",
  routine: "Routine",
  itinerary: "Itinerary",
};
const STATUS_TEXT: Record<Goal["status"], string> = {
  draft: "Not planned yet",
  planned: "Planned",
  done: "Done",
  archived: "Archived",
};
const field = "min-h-11 rounded-xl border border-border bg-surface px-3";

export function GoalsPage() {
  const goals = useGoals();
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
    <div className="mx-auto flex max-w-3xl flex-col gap-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">Goals</h1>
        <span className="flex gap-2">
          <Link to="/teams" className="inline-flex min-h-11 items-center rounded-full border border-border px-4 text-sm font-medium">
            Teams
          </Link>
          <Link to="/chat" className="inline-flex min-h-11 items-center rounded-full bg-accent px-4 text-sm font-medium text-white">
            Plan a new goal
          </Link>
        </span>
      </header>

      {goals.error && <p className="rounded-xl bg-care px-3 py-2 text-sm text-care-ink">Couldn't load your goals. Please refresh.</p>}
      {goals.data?.length === 0 && (
        <p className="rounded-2xl border border-border bg-surface p-4 text-muted">
          No goals yet. Tell AIm one in the Chat and it builds the plan with you.
        </p>
      )}

      <ul className="flex flex-col gap-2">
        {goals.data?.map((goal) => (
          <li key={goal.id} className="flex items-start justify-between gap-3 rounded-2xl border border-border bg-surface p-4">
            <div className="min-w-0">
              <p className="font-medium break-words">{goal.title}</p>
              <p className="text-sm text-muted">
                {[goal.domain, SHAPE_TEXT[goal.plan_shape], `due ${formatDay(goal.deadline)}`].filter(Boolean).join(" · ")}
              </p>
            </div>
            <span
              className={`shrink-0 rounded-full px-3 py-1 text-xs font-medium ${
                goal.status === "planned" ? "bg-accent-soft text-accent-ink" : goal.status === "done" ? "bg-success-soft text-success-ink" : "bg-routine text-muted"
              }`}
            >
              {STATUS_TEXT[goal.status]}
            </span>
          </li>
        ))}
      </ul>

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
    </div>
  );
}
