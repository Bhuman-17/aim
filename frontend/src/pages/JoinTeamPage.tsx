// JoinTeamPage.tsx — Opened from an invite email (/join/<token>): says what joining means and joins
// only when the person taps "Join team" (a link preview or a prefetch never joins anyone).
// Called by: App.tsx (route /join/:token).  Calls: hooks/useTeams.ts (POST /teams/invites/accept).
// Tested in: pages/TeamPage.test.tsx.
import { Link, useNavigate, useParams } from "react-router";
import { useAcceptInvite } from "../hooks/useTeams";

export function JoinTeamPage() {
  const { token = "" } = useParams();
  const accept = useAcceptInvite();
  const navigate = useNavigate();

  return (
    <div className="mx-auto flex max-w-[560px] flex-col gap-4 rounded-2xl border border-border bg-surface p-5">
      <h1 className="text-2xl font-semibold">Join a team</h1>
      <p className="text-sm">
        You were invited to a team on AIm. Members can see the team's shared goals and{" "}
        <strong>when you're busy</strong>, never what your events are.
      </p>
      {accept.error && (
        <p role="alert" className="rounded-xl bg-care px-3 py-2 text-sm text-care-ink">
          {accept.error.message}
        </p>
      )}
      <div className="flex gap-2">
        <button
          disabled={accept.isPending}
          onClick={() => accept.mutate(token, { onSuccess: (out) => navigate(`/teams/${out.team_id}`, { replace: true }) })}
          className="min-h-11 rounded-xl bg-accent px-4 font-medium text-white disabled:opacity-50"
        >
          {accept.isPending ? "Joining…" : "Join team"}
        </button>
        <Link to="/plans/new" className="inline-flex min-h-11 items-center rounded-xl border border-border px-4">
          Not now
        </Link>
      </div>
    </div>
  );
}
