// MembersSection.tsx — Who is in the team, their roles, invites (owner / lead) and "Leave team".
// Called by: pages/TeamPage.tsx.  Calls: hooks/useTeams.ts.  Tested in: pages/TeamPage.test.tsx.
// Leaving takes you back to your teams; goals you shared come back to you (the server does that).
// Roles: owner > lead (invite, change roles) > member > viewer (read only). The server checks every rule;
// this screen only hides what you can't do.
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useTeamActions } from "../../hooks/useTeams";
import type { TeamDetail, TeamInvite, TeamRole } from "../../types/api";

const ROLE_TEXT: Record<TeamRole, string> = { owner: "Owner", lead: "Lead", member: "Member", viewer: "Viewer" };
const field = "min-h-11 rounded-xl border border-border bg-surface px-3";

export function MembersSection({ team }: { team: TeamDetail }) {
  const actions = useTeamActions(team.id);
  const navigate = useNavigate();
  const canManage = team.my_role === "owner" || team.my_role === "lead";
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<TeamRole>("member");
  const [created, setCreated] = useState<TeamInvite | null>(null);
  const [confirm, setConfirm] = useState<string | null>(null);
  const error = actions.invite.error ?? actions.changeRole.error ?? actions.removeMember.error ?? actions.cancelInvite.error;

  return (
    <section aria-labelledby="members-heading" className="flex flex-col gap-3 rounded-2xl border border-border bg-surface p-4">
      <h2 id="members-heading" className="font-semibold">
        Members
      </h2>
      <ul className="flex flex-col divide-y divide-border">
        {team.members.map((m) => {
          const editable = canManage && !m.is_me && m.role !== "owner" && (team.my_role === "owner" || m.role !== "lead");
          return (
            <li key={m.user_id} className="flex flex-wrap items-center gap-2 py-2">
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium">
                  {m.name}
                  {m.is_me && <span className="text-muted"> (you)</span>}
                </p>
                {m.email && <p className="truncate text-xs text-muted">{m.email}</p>}
              </div>
              {editable ? (
                <label className="flex items-center gap-2 text-sm">
                  <span className="sr-only">Role of {m.name}</span>
                  <select
                    value={m.role}
                    className={field}
                    onChange={(e) => actions.changeRole.mutate({ userId: m.user_id, role: e.target.value as TeamRole })}
                  >
                    {team.my_role === "owner" && <option value="lead">Lead</option>}
                    <option value="member">Member</option>
                    <option value="viewer">Viewer</option>
                  </select>
                </label>
              ) : (
                <span className="rounded-full bg-accent-soft px-3 py-1 text-xs text-accent-ink">{ROLE_TEXT[m.role]}</span>
              )}
              {(editable || (m.is_me && m.role !== "owner")) &&
                (confirm === m.user_id ? (
                  <span className="flex gap-1">
                    <button
                      className="min-h-11 rounded-xl bg-care px-3 text-sm font-medium text-care-ink"
                      onClick={() =>
                        actions.removeMember.mutate(m.user_id, {
                          onSuccess: () => m.is_me && navigate("/teams", { replace: true }),
                          onSettled: () => setConfirm(null),
                        })
                      }
                    >
                      {m.is_me ? "Leave" : "Remove"}
                    </button>
                    <button className="min-h-11 px-2 text-sm text-muted underline" onClick={() => setConfirm(null)}>
                      Cancel
                    </button>
                  </span>
                ) : (
                  <button
                    aria-label={m.is_me ? "Leave team" : `Remove ${m.name}`}
                    className="min-h-11 rounded-xl border border-border px-3 text-sm text-care-ink"
                    onClick={() => setConfirm(m.user_id)}
                  >
                    {m.is_me ? "Leave team" : "Remove"}
                  </button>
                ))}
            </li>
          );
        })}
      </ul>

      {canManage && (
        <form
          className="flex flex-col gap-2 border-t border-border pt-3 sm:flex-row"
          onSubmit={(e) => {
            e.preventDefault();
            actions.invite.mutate(
              { email, role },
              {
                onSuccess: (invite) => {
                  setCreated(invite);
                  setEmail("");
                },
              },
            );
          }}
        >
          <label htmlFor="invite-email" className="sr-only">
            Email to invite
          </label>
          <input
            id="invite-email"
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="name@example.com"
            className={`${field} min-w-0 flex-1`}
          />
          <label className="sr-only" htmlFor="invite-role">
            Role
          </label>
          <select id="invite-role" value={role} onChange={(e) => setRole(e.target.value as TeamRole)} className={field}>
            {team.my_role === "owner" && <option value="lead">Lead</option>}
            <option value="member">Member</option>
            <option value="viewer">Viewer</option>
          </select>
          <button disabled={actions.invite.isPending} className="min-h-11 rounded-xl bg-accent px-4 font-medium text-white disabled:opacity-50">
            {actions.invite.isPending ? "Sending…" : "Invite"}
          </button>
        </form>
      )}

      {created && (
        <div role="status" className={`rounded-xl px-3 py-2 text-sm ${created.sent ? "bg-success-soft text-success-ink" : "bg-care text-care-ink"}`}>
          {created.sent ? `Invite sent to ${created.email}.` : `The email to ${created.email} couldn't be sent. Share this link instead:`}
          {!created.sent && created.link && (
            <div className="mt-2 flex gap-2">
              <input readOnly value={created.link} aria-label="Invite link" className={`${field} min-w-0 flex-1 text-xs`} />
              <button
                type="button"
                className="min-h-11 rounded-xl border border-border px-3"
                onClick={() => navigator.clipboard?.writeText(created.link ?? "")}
              >
                Copy
              </button>
            </div>
          )}
        </div>
      )}

      {team.invitations.length > 0 && (
        <div>
          <h3 className="text-sm font-semibold">Waiting to join</h3>
          <ul className="mt-1 flex flex-col gap-1">
            {team.invitations.map((i) => (
              <li key={i.id} className="flex items-center gap-2 text-sm">
                <span className="min-w-0 flex-1 truncate">
                  {i.email} · {ROLE_TEXT[i.role]}
                </span>
                <button
                  aria-label={`Cancel invite for ${i.email}`}
                  className="min-h-11 px-2 text-muted underline"
                  onClick={() => actions.cancelInvite.mutate(i.id)}
                >
                  Cancel
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      {error && (
        <p role="alert" className="rounded-xl bg-care px-3 py-2 text-sm text-care-ink">
          {error.message}
        </p>
      )}
    </section>
  );
}
