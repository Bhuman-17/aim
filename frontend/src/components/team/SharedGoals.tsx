// SharedGoals.tsx — The team's goals with their steps and who does each one; share one of your goals;
// the owner, or the person who shared it, can unshare a goal (it goes back to its creator with its steps and sessions).
// Each goal title opens its Goal page.
// Called by: pages/TeamPage.tsx.  Calls: hooks/useTeams.ts, hooks/usePilotData.ts (your goals).
// Tested in: pages/TeamPage.test.tsx.
// Assigning a step moves its future sessions into that person's calendar; if some now overlap their
// busy time, the message says how many (their events stay private: only "busy").
import { useState } from "react";
import { Link } from "react-router-dom";
import { useGoals } from "../../hooks/usePilotData";
import { useTeamActions, useTeams } from "../../hooks/useTeams";
import type { StepAssigned, TeamDetail, TeamStep } from "../../types/api";
import { minutesText } from "../progress/format";

const field = "min-h-11 rounded-xl border border-border bg-surface px-3";

export function SharedGoals({ team }: { team: TeamDetail }) {
  const actions = useTeamActions(team.id);
  const myGoals = useGoals();
  const teams = useTeams();
  const [share, setShare] = useState("");
  const [result, setResult] = useState<string | null>(null);
  const [unsharing, setUnsharing] = useState<string | null>(null);
  const me = team.members.find((m) => m.is_me);
  const names = new Map(team.members.map((m) => [m.user_id, m.is_me ? "Me" : m.name]));
  const workers = team.members.filter((m) => m.role !== "viewer");
  const teamSpaces = new Set((teams.data ?? []).map((t) => t.id));
  const shareable = (myGoals.data ?? []).filter((g) => g.status === "planned" && !teamSpaces.has(g.space_id));
  const manager = team.my_role === "owner" || team.my_role === "lead";

  const options = (step: TeamStep) => {
    if (manager) return workers;
    if (team.my_role === "member" && me && (step.assignee_id === null || step.assignee_id === me.user_id)) return [me];
    return null; // read only
  };

  const assign = (step: TeamStep, value: string) => {
    const assigneeId = value || null;
    actions.assignStep.mutate(
      { stepId: step.id, assigneeId },
      {
        onSuccess: (out: StepAssigned) => {
          const who = assigneeId ? names.get(assigneeId) ?? "them" : null;
          const moved = out.moved_sessions
            ? ` ${out.moved_sessions} session${out.moved_sessions === 1 ? "" : "s"} moved to ${who === "Me" ? "your" : `${who}'s`} calendar.`
            : "";
          const clash = out.clashing_sessions
            ? ` ${out.clashing_sessions} overlap${out.clashing_sessions === 1 ? "s" : ""} busy time: move ${out.clashing_sessions === 1 ? "it" : "them"} in the calendar.`
            : "";
          setResult(`"${step.title}" ${who ? `is now ${who === "Me" ? "yours" : `${who}'s`}` : "is unassigned"}.${moved}${clash}`);
        },
      },
    );
  };

  return (
    <section aria-labelledby="goals-heading" className="flex flex-col gap-3 rounded-2xl border border-border bg-surface p-4">
      <h2 id="goals-heading" className="font-semibold">
        Shared goals
      </h2>
      {team.goals.length === 0 && <p className="text-sm text-muted">No shared goals yet. Share one of yours below.</p>}
      {team.goals.map((goal) => (
        <div key={goal.id} className="flex flex-col gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="min-w-0 flex-1 font-medium">
              <Link to={`/goals/${goal.id}`} className="inline-flex min-h-11 items-center text-ink hover:underline">
                {goal.title}
              </Link>{" "}
              <span className="text-sm font-normal text-muted">
                · due {new Date(goal.deadline).toLocaleDateString(undefined, { day: "numeric", month: "short" })}
              </span>
            </h3>
            {(team.my_role === "owner" || goal.shared_by === me?.user_id) &&
              (unsharing === goal.id ? (
                <span className="flex gap-1">
                  <button
                    className="min-h-11 rounded-xl bg-care px-3 text-sm font-medium text-care-ink disabled:opacity-50"
                    disabled={actions.unshareGoal.isPending}
                    onClick={() =>
                      actions.unshareGoal.mutate(goal.id, {
                        onSuccess: () =>
                          setResult(`"${goal.title}" is no longer shared. It keeps its steps and calendar sessions.`),
                        onSettled: () => setUnsharing(null),
                      })
                    }
                  >
                    Unshare
                  </button>
                  <button className="min-h-11 px-2 text-sm text-muted underline" onClick={() => setUnsharing(null)}>
                    Cancel
                  </button>
                </span>
              ) : (
                <button
                  aria-label={`Unshare ${goal.title}`}
                  className="min-h-11 rounded-xl border border-border px-3 text-sm text-muted"
                  onClick={() => setUnsharing(goal.id)}
                >
                  Unshare
                </button>
              ))}
          </div>
          <ol className="flex flex-col divide-y divide-border">
            {goal.steps.map((step) => {
              const choices = options(step);
              return (
                <li key={step.id} className="flex flex-col gap-2 py-2 sm:flex-row sm:items-center">
                  <span className="min-w-0 flex-1 text-sm">
                    <span className="text-muted">{step.position}.</span> {step.title}{" "}
                    <span className="text-muted">· {minutesText(step.est_minutes)}</span>
                  </span>
                  {choices ? (
                    <label className="text-sm">
                      <span className="sr-only">Who does {step.title}</span>
                      <select
                        value={step.assignee_id ?? ""}
                        disabled={actions.assignStep.isPending}
                        onChange={(e) => assign(step, e.target.value)}
                        className={`${field} w-full sm:w-48`}
                      >
                        <option value="">Not assigned</option>
                        {choices.map((m) => (
                          <option key={m.user_id} value={m.user_id}>
                            {m.is_me ? "Me" : m.name}
                          </option>
                        ))}
                      </select>
                    </label>
                  ) : (
                    <span className="text-sm text-muted">{step.assignee_id ? names.get(step.assignee_id) : "Not assigned"}</span>
                  )}
                </li>
              );
            })}
          </ol>
        </div>
      ))}
      {result && (
        <p role="status" className="rounded-xl bg-accent-soft px-3 py-2 text-sm text-accent-ink">
          {result}
        </p>
      )}

      {team.my_role !== "viewer" && shareable.length > 0 && (
        <form
          className="flex flex-col gap-2 border-t border-border pt-3 sm:flex-row"
          onSubmit={(e) => {
            e.preventDefault();
            if (share) actions.shareGoal.mutate(share, { onSuccess: () => setShare("") });
          }}
        >
          <label htmlFor="share-goal" className="sr-only">
            Goal to share
          </label>
          <select id="share-goal" value={share} onChange={(e) => setShare(e.target.value)} className={`${field} min-w-0 flex-1`}>
            <option value="">Share one of your goals…</option>
            {shareable.map((g) => (
              <option key={g.id} value={g.id}>
                {g.title}
              </option>
            ))}
          </select>
          <button disabled={!share || actions.shareGoal.isPending} className="min-h-11 rounded-xl bg-accent px-4 font-medium text-white disabled:opacity-50">
            Share with team
          </button>
        </form>
      )}
      {(actions.assignStep.error ?? actions.shareGoal.error ?? actions.unshareGoal.error) && (
        <p role="alert" className="rounded-xl bg-care px-3 py-2 text-sm text-care-ink">
          {(actions.assignStep.error ?? actions.shareGoal.error ?? actions.unshareGoal.error)?.message}
        </p>
      )}
    </section>
  );
}
