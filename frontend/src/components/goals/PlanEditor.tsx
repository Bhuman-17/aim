// PlanEditor.tsx — Change a booked plan on the Goal page: rename / move / delete / add steps, the
// deadline, hours per day and the budget. Every change is a preview first (what changes, does it
// fit, the new sessions), then Approve or Discard; an applied change can be undone from "Changes".
// Numbers come from the user's own input; the backend's skills schedule them (CLAUDE.md rule 1).
// Steps with done work can't be removed (the backend says so); done sessions are never moved.
// Called by: pages/GoalDetailPage.tsx.
// Calls: api/pilotApi.ts goalsApi.proposeEdit / revisions / actOnRevision.
// Tested in: components/goals/PlanEditor.test.tsx.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ApiError } from "../../api/apiClient";
import { goalsApi, type PlanChangeAction } from "../../api/pilotApi";
import type { Goal, GoalEdit, GoalRevision, GoalStep } from "../../types/api";
import { formatDay, formatTime } from "../../utils/time";

interface DraftStep {
  key: string;
  id?: string;
  title: string;
  hours: string; // as typed; minutes = hours x 60
}

const HOURS_PER_DAY = ["", "0.5", "1", "1.5", "2", "3", "4", "6"];
const input = "min-h-11 w-full rounded-xl border border-border bg-surface px-3";
const small = "min-h-11 min-w-11 rounded-xl border border-border px-3 text-sm hover:border-accent disabled:opacity-40";

const toHours = (minutes: number) => String(Math.round((minutes / 60) * 4) / 4);
const toMinutes = (hours: string) => Math.round(Number(hours) * 60);
const dayOf = (iso: string) => iso.slice(0, 10);

function message(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  return "Couldn't do that. Please try again.";
}

/** The steps as the user edited them -> the edit, sending only what changed. */
export function buildEdit(
  goal: Goal,
  steps: GoalStep[],
  form: { title: string; deadline: string; hoursPerDay: string; budget: string; draft: DraftStep[] },
): GoalEdit {
  const edit: GoalEdit = {};
  if (form.title.trim() && form.title.trim() !== goal.title) edit.title = form.title.trim();
  if (form.deadline && form.deadline !== dayOf(goal.deadline)) edit.deadline = form.deadline;
  if (form.hoursPerDay) edit.hours_per_day = Number(form.hoursPerDay);
  if (goal.budget && form.budget && Number(form.budget) !== goal.budget.total_inr) {
    edit.budget_total_inr = Math.round(Number(form.budget));
  }
  const now = form.draft.map((d) => ({ id: d.id, title: d.title.trim(), est_minutes: toMinutes(d.hours) }));
  const same =
    now.length === steps.length &&
    now.every((d, i) => d.id === steps[i].id && d.title === steps[i].title && d.est_minutes === steps[i].est_minutes);
  if (!same) edit.steps = now.map((d) => (d.id ? d : { title: d.title, est_minutes: d.est_minutes }));
  return edit;
}

export function PlanEditor({ goal, steps }: { goal: Goal; steps: GoalStep[] }) {
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const [title, setTitle] = useState(goal.title);
  const [deadline, setDeadline] = useState(dayOf(goal.deadline));
  const [hoursPerDay, setHoursPerDay] = useState("");
  const [budget, setBudget] = useState(goal.budget ? String(goal.budget.total_inr) : "");
  const [draft, setDraft] = useState<DraftStep[]>([]);
  const [preview, setPreview] = useState<GoalRevision | null>(null);
  const [notice, setNotice] = useState("");
  const revisions = useQuery({ queryKey: ["goal-revisions", goal.id], queryFn: () => goalsApi.revisions(goal.id) });

  const refresh = () => {
    for (const key of [["goals"], ["goal-steps", goal.id], ["goal-revisions", goal.id], ["calendar"], ["free-slots"], ["progress"]]) {
      client.invalidateQueries({ queryKey: key });
    }
  };
  const propose = useMutation({
    mutationFn: (edit: GoalEdit) => goalsApi.proposeEdit(goal.id, edit),
    onSuccess: (r) => setPreview(r),
  });
  const act = useMutation({
    mutationFn: ({ id, action }: { id: string; action: PlanChangeAction }) => goalsApi.actOnRevision(id, action),
    onSuccess: (_r, { action }) => {
      setPreview(null);
      if (action === "approve") {
        setOpen(false);
        setNotice("Plan updated. You can undo it under Changes.");
      } else if (action === "undo") setNotice("Change undone. The plan is back as it was.");
      else setNotice("");
      refresh();
    },
  });

  const start = () => {
    setTitle(goal.title);
    setDeadline(dayOf(goal.deadline));
    setHoursPerDay("");
    setBudget(goal.budget ? String(goal.budget.total_inr) : "");
    setDraft(steps.map((s) => ({ key: s.id, id: s.id, title: s.title, hours: toHours(s.est_minutes) })));
    setPreview(null);
    setNotice("");
    propose.reset();
    setOpen(true);
  };
  const update = (key: string, patch: Partial<DraftStep>) =>
    setDraft((d) => d.map((s) => (s.key === key ? { ...s, ...patch } : s)));
  const move = (index: number, by: number) =>
    setDraft((d) => {
      const next = [...d];
      const [item] = next.splice(index, 1);
      next.splice(index + by, 0, item);
      return next;
    });
  const invalid = draft.some((d) => !d.title.trim() || !(toMinutes(d.hours) >= 15 && toMinutes(d.hours) <= 6000));
  const edit = open ? buildEdit(goal, steps, { title, deadline, hoursPerDay, budget, draft }) : {};
  const nothing = Object.keys(edit).length === 0;
  const latest = (revisions.data ?? []).filter((r) => r.status !== "proposed").slice(0, 5);

  return (
    <section aria-labelledby="edit-plan-title" className="aim-no-print rounded-2xl border border-border bg-surface p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="edit-plan-title" className="font-semibold">
          Change this plan
        </h2>
        {!open && (
          <button type="button" onClick={start} className={`${small} font-semibold text-accent-ink`}>
            Edit plan
          </button>
        )}
      </div>
      {!open && (
        <p className="text-sm text-muted">
          Rename, move, add or remove steps, or change the deadline, hours per day or budget. You'll see a preview first.
        </p>
      )}
      {notice && (
        <p role="status" className="mt-2 rounded-xl bg-accent-soft px-3 py-2 text-sm text-accent-ink">
          {notice}
        </p>
      )}

      {open && !preview && (
        <form
          className="mt-3 flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (!invalid && !nothing) propose.mutate(edit);
          }}
        >
          <label className="flex flex-col gap-1 text-sm">
            Plan name
            <input className={input} value={title} maxLength={300} onChange={(e) => setTitle(e.target.value)} />
          </label>
          <div className="grid gap-3 sm:grid-cols-3">
            <label className="flex flex-col gap-1 text-sm">
              Deadline
              <input type="date" className={input} value={deadline} onChange={(e) => setDeadline(e.target.value)} />
            </label>
            <label className="flex flex-col gap-1 text-sm">
              Hours per day
              <select className={input} value={hoursPerDay} onChange={(e) => setHoursPerDay(e.target.value)}>
                {HOURS_PER_DAY.map((h) => (
                  <option key={h} value={h}>
                    {h ? `${h} h` : "As now"}
                  </option>
                ))}
              </select>
            </label>
            {goal.budget && (
              <label className="flex flex-col gap-1 text-sm">
                Budget (₹)
                <input
                  type="number"
                  inputMode="numeric"
                  min={0}
                  className={input}
                  value={budget}
                  onChange={(e) => setBudget(e.target.value)}
                />
              </label>
            )}
          </div>

          <fieldset className="flex flex-col gap-2">
            <legend className="mb-1 text-sm font-medium">Steps, in order</legend>
            <ol className="flex flex-col gap-2">
              {draft.map((d, i) => (
                <li key={d.key} className="flex flex-col gap-2 rounded-xl border border-border p-2 sm:flex-row sm:items-center">
                  <input
                    aria-label={`Step ${i + 1} title`}
                    className={`${input} sm:flex-1`}
                    value={d.title}
                    maxLength={300}
                    onChange={(e) => update(d.key, { title: e.target.value })}
                  />
                  <div className="flex items-center gap-2">
                    <input
                      aria-label={`Step ${i + 1} hours`}
                      type="number"
                      min={0.25}
                      max={100}
                      step={0.25}
                      className="min-h-11 w-20 rounded-xl border border-border bg-surface px-2"
                      value={d.hours}
                      onChange={(e) => update(d.key, { hours: e.target.value })}
                    />
                    <span className="text-sm text-muted">h</span>
                    <button type="button" className={small} aria-label={`Move step ${i + 1} up`} disabled={i === 0} onClick={() => move(i, -1)}>
                      ↑
                    </button>
                    <button
                      type="button"
                      className={small}
                      aria-label={`Move step ${i + 1} down`}
                      disabled={i === draft.length - 1}
                      onClick={() => move(i, 1)}
                    >
                      ↓
                    </button>
                    <button
                      type="button"
                      className={`${small} text-care-ink`}
                      aria-label={`Remove step ${i + 1}`}
                      disabled={draft.length === 1}
                      onClick={() => setDraft((all) => all.filter((s) => s.key !== d.key))}
                    >
                      ✕
                    </button>
                  </div>
                </li>
              ))}
            </ol>
            <button
              type="button"
              className={`${small} w-fit`}
              onClick={() => setDraft((all) => [...all, { key: `new-${Date.now()}`, title: "", hours: "1" }])}
            >
              + Add a step
            </button>
          </fieldset>

          {invalid && <p className="text-sm text-care-ink">Every step needs a title and between 15 minutes and 100 hours.</p>}
          {propose.isError && (
            <p role="alert" className="text-sm text-care-ink">
              {message(propose.error)}
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            <button
              type="submit"
              disabled={invalid || nothing || propose.isPending}
              className="min-h-11 rounded-xl bg-accent px-5 text-sm font-semibold text-white disabled:opacity-50"
            >
              {propose.isPending ? "Working it out…" : "Preview changes"}
            </button>
            <button type="button" className={small} onClick={() => setOpen(false)}>
              Cancel
            </button>
          </div>
        </form>
      )}

      {preview && (
        <div className="mt-3 flex flex-col gap-3" aria-label="Preview of the change">
          <h3 className="text-sm font-semibold">What changes</h3>
          <ul className="list-disc pl-5 text-sm">
            {preview.summary.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
          {!preview.fits && (
            <p className="rounded-xl bg-care px-3 py-2 text-sm text-care-ink">
              Not everything fits before the deadline. Try more hours per day or a later deadline.
            </p>
          )}
          {preview.sessions.length > 0 && (
            <ul className="flex flex-col divide-y divide-border text-sm">
              {preview.sessions.slice(0, 5).map((s) => (
                <li key={s.starts_at} className="flex flex-wrap justify-between gap-2 py-1">
                  <span className="min-w-0 break-words">{s.step_title}</span>
                  <span className="tabular-nums text-muted">
                    {formatDay(s.starts_at)}, {formatTime(s.starts_at)}
                  </span>
                </li>
              ))}
              {preview.sessions.length > 5 && <li className="py-1 text-muted">and {preview.sessions.length - 5} more</li>}
            </ul>
          )}
          {act.isError && (
            <p role="alert" className="text-sm text-care-ink">
              {message(act.error)}
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={act.isPending}
              onClick={() => act.mutate({ id: preview.id, action: "approve" })}
              className="min-h-11 rounded-xl bg-accent px-5 text-sm font-semibold text-white disabled:opacity-50"
            >
              Approve change
            </button>
            <button type="button" className={small} disabled={act.isPending} onClick={() => setPreview(null)}>
              Keep editing
            </button>
            <button
              type="button"
              className={small}
              disabled={act.isPending}
              onClick={() => {
                act.mutate({ id: preview.id, action: "reject" });
                setOpen(false);
              }}
            >
              Discard
            </button>
          </div>
        </div>
      )}

      {latest.length > 0 && (
        <div className="mt-4 border-t border-border pt-3">
          <h3 className="text-sm font-semibold">Changes</h3>
          <ul className="mt-1 flex flex-col divide-y divide-border text-sm">
            {latest.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <span className="min-w-0 flex-1 break-words">
                  {r.summary[0] ?? "Plan changed"}
                  <span className="block text-xs text-muted">
                    {formatDay(r.created_at)} · {r.source === "chat" ? "from the chat" : "on this page"} ·{" "}
                    {{ applied: "applied", rejected: "discarded", undone: "undone", proposed: "preview" }[r.status]}
                  </span>
                </span>
                {r.can_undo && (
                  <button
                    type="button"
                    className={small}
                    disabled={act.isPending}
                    onClick={() => act.mutate({ id: r.id, action: "undo" })}
                  >
                    Undo
                  </button>
                )}
              </li>
            ))}
          </ul>
          {act.isError && !preview && (
            <p role="alert" className="text-sm text-care-ink">
              {message(act.error)}
            </p>
          )}
        </div>
      )}
    </section>
  );
}
