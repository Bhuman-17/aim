// teamsApi.ts — Teams-lite endpoints: teams, invites, roles, shared goals, assignments, common free slots.
// Called by: hooks/useTeams.ts.  Calls: apiClient.ts.  Tested in: pages/TeamPage.test.tsx (mocked).
import type { CommonSlot, StepAssigned, Team, TeamDetail, TeamGoal, TeamInvite, TeamMember, TeamRole } from "../types/api";
import { apiRequest } from "./apiClient";

const post = (body: unknown) => ({ method: "POST", body: JSON.stringify(body) });

export const teamsApi = {
  list: () => apiRequest<Team[]>("/teams"),
  create: (name: string) => apiRequest<Team>("/teams", post({ name })),
  get: (teamId: string) => apiRequest<TeamDetail>(`/teams/${teamId}`),
  invite: (teamId: string, email: string, role: TeamRole) =>
    apiRequest<TeamInvite>(`/teams/${teamId}/invites`, post({ email, role })),
  cancelInvite: (teamId: string, inviteId: string) =>
    apiRequest<void>(`/teams/${teamId}/invites/${inviteId}`, { method: "DELETE" }),
  /** The token travels in the body, not the URL, so it doesn't end up in server logs. */
  accept: (token: string) => apiRequest<{ team_id: string; name: string }>("/teams/invites/accept", post({ token })),
  changeRole: (teamId: string, userId: string, role: TeamRole) =>
    apiRequest<TeamMember>(`/teams/${teamId}/members/${userId}`, { method: "PATCH", body: JSON.stringify({ role }) }),
  removeMember: (teamId: string, userId: string) =>
    apiRequest<void>(`/teams/${teamId}/members/${userId}`, { method: "DELETE" }),
  shareGoal: (teamId: string, goalId: string) => apiRequest<TeamGoal>(`/teams/${teamId}/goals`, post({ goal_id: goalId })),
  assignStep: (teamId: string, stepId: string, assigneeId: string | null) =>
    apiRequest<StepAssigned>(`/teams/${teamId}/steps/${stepId}`, {
      method: "PATCH",
      body: JSON.stringify({ assignee_id: assigneeId }),
    }),
  freeSlots: (teamId: string, start: Date, end: Date, minutes: number) =>
    apiRequest<CommonSlot[]>(
      `/teams/${teamId}/free-slots?start=${encodeURIComponent(start.toISOString())}&end=${encodeURIComponent(
        end.toISOString(),
      )}&minutes=${minutes}`,
    ),
};
