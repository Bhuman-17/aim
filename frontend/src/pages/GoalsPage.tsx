// GoalsPage.tsx — Day 1: list goals and create one from a form (priority score comes from the backend skill).
// Day 2 adds "Plan with Pilot", which opens the chat flow for a goal.
import { useState, type FormEvent } from "react";
import { useCreateGoal, useGoals } from "../hooks/usePilotData";
import type { GoalType, Importance, Priority } from "../types/api";
import { formatDay } from "../utils/time";

const GOAL_TYPES: GoalType[] = ["study", "project", "work", "trip", "personal"];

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
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <h1 className="text-2xl font-semibold">Goals</h1>

      <form onSubmit={submit} className="grid gap-2 rounded-xl bg-white p-4 shadow-sm sm:grid-cols-2">
        <input required minLength={3} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Build an agentic RAG project" className="rounded border p-2 sm:col-span-2" />
        <select value={goalType} onChange={(e) => setGoalType(e.target.value as GoalType)} className="rounded border p-2">
          {GOAL_TYPES.map((t) => <option key={t}>{t}</option>)}
        </select>
        <input required type="date" value={deadline} onChange={(e) => setDeadline(e.target.value)} className="rounded border p-2" />
        <select value={priority} onChange={(e) => setPriority(e.target.value as Priority)} className="rounded border p-2">
          <option>low</option><option>medium</option><option>high</option>
        </select>
        <select value={importance} onChange={(e) => setImportance(e.target.value as Importance)} className="rounded border p-2">
          <option>flexible</option><option>normal</option><option>critical</option>
        </select>
        <button className="rounded-lg bg-slate-900 px-4 py-2 text-white sm:col-span-2" disabled={createGoal.isPending}>
          Add goal
        </button>
        {createGoal.error && <p className="text-sm text-red-600 sm:col-span-2">{createGoal.error.message}</p>}
      </form>

      <ul className="flex flex-col gap-2">
        {goals.data?.map((goal) => (
          <li key={goal.id} className="flex items-center justify-between rounded-lg bg-white p-3 shadow-sm">
            <div>
              <p className="font-medium">{goal.title}</p>
              <p className="text-sm text-slate-500">
                {goal.goal_type} · due {formatDay(goal.deadline)} · {goal.status}
              </p>
            </div>
            <span className="rounded-full bg-slate-100 px-3 py-1 text-sm" title="Priority score from the tested skill">
              {goal.priority_score}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
