// TeamsPage.tsx — Your teams (Teams-lite): the list and "Create a team".
// Called by: App.tsx (route /teams; side navigation on laptops, a link on the Goals page on phones).
// Calls: hooks/useTeams.ts.  Tested in: pages/TeamPage.test.tsx.
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useCreateTeam, useTeams } from "../hooks/useTeams";
import { EmptyState } from "../components/common/EmptyState";

const ROLE_TEXT = { owner: "Owner", lead: "Lead", member: "Member", viewer: "Viewer" } as const;

export function TeamsPage() {
  const teams = useTeams();
  const create = useCreateTeam();
  const navigate = useNavigate();
  const [name, setName] = useState("");

  return (
    <div className="mx-auto flex max-w-[720px] flex-col gap-4">
      <div>
        <h1 className="text-2xl font-semibold">Teams</h1>
        <p className="text-sm text-muted">
          Share a goal, split its steps, and find a time when everyone is free. Teammates see when you're busy, never what.
        </p>
      </div>

      {teams.isLoading && <p className="text-muted">Loading…</p>}
      {teams.error && (
        <p role="alert" className="rounded-xl bg-care px-3 py-2 text-sm text-care-ink">
          {teams.error.message}
        </p>
      )}
      {teams.isSuccess && teams.data.length === 0 && (
        <EmptyState title="You're not in a team yet">
          Name a team below, invite people by email, then share a goal and split its steps.
        </EmptyState>
      )}
      <ul className="flex flex-col gap-2">
        {(teams.data ?? []).map((t) => (
          <li key={t.id}>
            <Link
              to={`/teams/${t.id}`}
              className="flex min-h-11 items-center justify-between gap-3 rounded-2xl border border-border bg-surface p-4 hover:border-accent"
            >
              <span className="min-w-0 truncate font-medium">{t.name}</span>
              <span className="shrink-0 text-sm text-muted">
                {ROLE_TEXT[t.role]} · {t.member_count} {t.member_count === 1 ? "person" : "people"}
              </span>
            </Link>
          </li>
        ))}
      </ul>

      <form
        className="flex flex-col gap-2 rounded-2xl border border-border bg-surface p-4 sm:flex-row"
        onSubmit={(e) => {
          e.preventDefault();
          create.mutate(name, { onSuccess: (team) => navigate(`/teams/${team.id}`) });
        }}
      >
        <label htmlFor="team-name" className="sr-only">
          Team name
        </label>
        <input
          id="team-name"
          required
          maxLength={200}
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="New team name, e.g. Launch crew"
          className="min-h-11 min-w-0 flex-1 rounded-xl border border-border bg-surface px-3"
        />
        <button disabled={create.isPending || !name.trim()} className="min-h-11 rounded-xl bg-accent px-4 font-medium text-white disabled:opacity-50">
          Create team
        </button>
      </form>
      {create.error && (
        <p role="alert" className="rounded-xl bg-care px-3 py-2 text-sm text-care-ink">
          {create.error.message}
        </p>
      )}
    </div>
  );
}
