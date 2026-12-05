// TeamPage.tsx — One team: members and invites, shared goals with who does each step, when everyone
// is free, the workload chart, and (owner only) deleting the team.
// Called by: App.tsx (route /teams/:teamId).  Calls: hooks/useTeams.ts, components/team/*.
// Tested in: pages/TeamPage.test.tsx.
// Phones: one column; laptops: two columns. The chart sits in its own ErrorBoundary.
import { Link, useParams } from "react-router-dom";
import { ErrorBoundary } from "../components/common/ErrorBoundary";
import { CommonSlots } from "../components/team/CommonSlots";
import { DeleteTeamSection } from "../components/team/DeleteTeamSection";
import { MembersSection } from "../components/team/MembersSection";
import { SharedGoals } from "../components/team/SharedGoals";
import { WorkloadChart } from "../components/team/WorkloadChart";
import { useTeam } from "../hooks/useTeams";

export function TeamPage() {
  const { teamId = "" } = useParams();
  const team = useTeam(teamId);

  return (
    <div className="mx-auto flex max-w-[1200px] flex-col gap-4">
      <Link to="/teams" className="inline-flex min-h-11 items-center gap-1 self-start text-sm text-muted hover:text-ink">
        <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <path d="M15 18l-6-6 6-6" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        All teams
      </Link>
      {team.isLoading && <p className="text-muted">Loading…</p>}
      {team.error && (
        <p role="alert" className="rounded-xl bg-care px-3 py-2 text-sm text-care-ink">
          {team.error.message}
        </p>
      )}
      {team.data && (
        <>
          <h1 className="text-2xl font-semibold">{team.data.name}</h1>
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="flex min-w-0 flex-col gap-4">
              <SharedGoals team={team.data} />
              <ErrorBoundary
                fallback={
                  <p role="alert" className="rounded-xl bg-care px-3 py-2 text-sm text-care-ink">
                    The workload chart couldn't load.
                  </p>
                }
              >
                <WorkloadChart workload={team.data.workload} />
              </ErrorBoundary>
            </div>
            <div className="flex min-w-0 flex-col gap-4">
              <CommonSlots teamId={team.data.id} />
              <MembersSection team={team.data} />
              {team.data.my_role === "owner" && <DeleteTeamSection team={team.data} />}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
