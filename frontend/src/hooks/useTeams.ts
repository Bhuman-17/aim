// useTeams.ts — Data hooks for Teams-lite. After a change the team (and calendar, for assignments) refresh.
// Called by: pages/TeamsPage.tsx, pages/TeamPage.tsx, pages/JoinTeamPage.tsx, components/team/*.
// Calls: api/teamsApi.ts.  Tested in: pages/TeamPage.test.tsx.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { teamsApi } from "../api/teamsApi";
import type { TeamRole } from "../types/api";

export const useTeams = () => useQuery({ queryKey: ["teams"], queryFn: teamsApi.list });
export const useTeam = (teamId: string) => useQuery({ queryKey: ["team", teamId], queryFn: () => teamsApi.get(teamId) });

export const useCommonSlots = (teamId: string, start: Date, end: Date, minutes: number) =>
  useQuery({
    queryKey: ["team-slots", teamId, start.toISOString(), end.toISOString(), minutes],
    queryFn: () => teamsApi.freeSlots(teamId, start, end, minutes),
  });

export function useCreateTeam() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (name: string) => teamsApi.create(name),
    onSuccess: () => client.invalidateQueries({ queryKey: ["teams"] }),
  });
}

export function useAcceptInvite() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (token: string) => teamsApi.accept(token),
    onSuccess: () => client.invalidateQueries({ queryKey: ["teams"] }),
  });
}

/** Every change inside one team: refresh that team, and the calendar/goals it can touch. */
export function useTeamActions(teamId: string) {
  const client = useQueryClient();
  const refresh = () => {
    client.invalidateQueries({ queryKey: ["team", teamId] });
    client.invalidateQueries({ queryKey: ["teams"] });
  };
  const refreshAll = () => {
    refresh();
    for (const key of ["calendar", "free-slots", "goals", "progress", "team-slots"]) {
      client.invalidateQueries({ queryKey: [key] });
    }
  };
  return {
    invite: useMutation({
      mutationFn: ({ email, role }: { email: string; role: TeamRole }) => teamsApi.invite(teamId, email, role),
      onSuccess: refresh,
    }),
    cancelInvite: useMutation({ mutationFn: (inviteId: string) => teamsApi.cancelInvite(teamId, inviteId), onSuccess: refresh }),
    changeRole: useMutation({
      mutationFn: ({ userId, role }: { userId: string; role: TeamRole }) => teamsApi.changeRole(teamId, userId, role),
      onSuccess: refresh,
    }),
    removeMember: useMutation({ mutationFn: (userId: string) => teamsApi.removeMember(teamId, userId), onSuccess: refreshAll }),
    shareGoal: useMutation({ mutationFn: (goalId: string) => teamsApi.shareGoal(teamId, goalId), onSuccess: refreshAll }),
    unshareGoal: useMutation({ mutationFn: (goalId: string) => teamsApi.unshareGoal(teamId, goalId), onSuccess: refreshAll }),
    deleteTeam: useMutation({
      mutationFn: () => teamsApi.remove(teamId),
      onSuccess: () => {
        client.removeQueries({ queryKey: ["team", teamId] });
        refreshAll();
      },
    }),
    assignStep: useMutation({
      mutationFn: ({ stepId, assigneeId }: { stepId: string; assigneeId: string | null }) =>
        teamsApi.assignStep(teamId, stepId, assigneeId),
      onSuccess: refreshAll,
    }),
  };
}
