// DeleteTeamSection.tsx — "Delete team" for the team owner, with a second tap to confirm.
// Called by: pages/TeamPage.tsx (owners only).  Calls: hooks/useTeams.ts.  Tested in: pages/TeamPage.test.tsx.
// Deleting never deletes anyone's goals or calendar: every shared goal goes back to the person who
// shared it, with its steps and sessions. The server checks the owner rule again.
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useTeamActions } from "../../hooks/useTeams";
import type { TeamDetail } from "../../types/api";

export function DeleteTeamSection({ team }: { team: TeamDetail }) {
  const actions = useTeamActions(team.id);
  const navigate = useNavigate();
  const [confirming, setConfirming] = useState(false);

  return (
    <section aria-labelledby="delete-team-heading" className="flex flex-col gap-2 rounded-2xl border border-border bg-surface p-4">
      <h2 id="delete-team-heading" className="font-semibold">
        Delete team
      </h2>
      <p className="text-sm text-muted">
        Removes the team, its members and its invites. Each shared goal goes back to the person who shared it, with its steps
        and calendar sessions. Nobody's own goals or calendar are deleted.
      </p>
      {confirming ? (
        <div className="flex flex-wrap gap-2">
          <button
            className="min-h-11 rounded-xl bg-care px-4 text-sm font-medium text-care-ink disabled:opacity-50"
            disabled={actions.deleteTeam.isPending}
            onClick={() => actions.deleteTeam.mutate(undefined, { onSuccess: () => navigate("/teams", { replace: true }) })}
          >
            Yes, delete “{team.name}”
          </button>
          <button className="min-h-11 px-2 text-sm text-muted underline" onClick={() => setConfirming(false)}>
            Cancel
          </button>
        </div>
      ) : (
        <button
          className="min-h-11 self-start rounded-xl border border-border px-4 text-sm text-care-ink"
          onClick={() => setConfirming(true)}
        >
          Delete team…
        </button>
      )}
      {actions.deleteTeam.error && (
        <p role="alert" className="rounded-xl bg-care px-3 py-2 text-sm text-care-ink">
          {actions.deleteTeam.error.message}
        </p>
      )}
    </section>
  );
}
