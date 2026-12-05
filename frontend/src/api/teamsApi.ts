// teamsApi.ts — Teams-lite endpoints: teams (create, delete), invites, roles, leave/remove, shared goals
// (share, unshare), assignments, common free slots.
// Called by: hooks/useTeams.ts.  Calls: apiClient.ts.  Tested in: pages/TeamPage.test.tsx (mocked).
import type {
  CommonSlot,
  GoalUnshared,
  StepAssigned,
  Team,
  TeamDeleted,
  TeamDetail,
  TeamGoal,
  TeamInvite,
  TeamMember,
  TeamRole,
} from "../types/api";
import { apiRequest } from "./apiClient";

const post = (body: unknown) => ({ method: "POST", body: JSON.stringify(body) });

export const teamsApi = {
  list: () => apiRequest<Team[]>("/teams"),
  create: (name: string) => apiRequest<Team>("/teams", post({ name })),
  get: (teamId: string) => apiRequest<TeamDetail>(`/teams/${teamId}`),
  /** Owner only. Shared goals go back to their creators; nobody's goals or sessions are deleted. */
  remove: (teamId: string) => apiRequest<TeamDeleted>(`/teams/${teamId}`, { method: "DELETE" }),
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
  /** Owner only. The goal, its steps and its sessions stay; it moves back to its creator. */
  unshareGoal: (teamId: string, goalId: string) =>
    apiRequest<GoalUnshared>(`/teams/${teamId}/goals/${goalId}`, { method: "DELETE" }),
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
