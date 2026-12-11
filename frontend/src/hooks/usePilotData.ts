// usePilotData.ts — Data hooks: fetch, cache and refresh backend data with TanStack Query.
// Called by: pages.  Calls: api/pilotApi.ts.
// After a change (new goal, new event) we "invalidate" the related queries so screens refresh.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { calendarApi, eventsApi, goalsApi, meApi, planChangesApi, sessionsApi, type PlanChangeAction } from "../api/pilotApi";
import { chatApi } from "../api/chatApi";
import type { Area, EventCreate, EventUpdate, GoalCreate, OccurrenceScope, Preferences, SessionMark } from "../types/api";

export const useMe = () => useQuery({ queryKey: ["me"], queryFn: meApi.get });

export function useAcceptTerms() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: meApi.acceptTerms,
    onSuccess: (me) => client.setQueryData(["me"], me),
  });
}

export function useUpdateProfile() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (name: string) => meApi.updateProfile(name),
    onSuccess: (me) => client.setQueryData(["me"], me),
  });
}

/** Past chats, newest first (GET /chats); `query` searches titles and messages. */
export const useChats = (query = "") =>
  useQuery({ queryKey: ["chats", query.trim()], queryFn: () => chatApi.list(query) });

export const useGoals = () => useQuery({ queryKey: ["goals"], queryFn: goalsApi.list });
export const useGoal = (goalId: string) =>
  useQuery({ queryKey: ["goals", goalId], queryFn: () => goalsApi.get(goalId) });

export const useGoalSteps = (goalId: string) =>
  useQuery({ queryKey: ["goal-steps", goalId], queryFn: () => goalsApi.steps(goalId) });

/** A travel plan's extras. The server caches places, weather and rates, so 30 minutes fresh is plenty. */
export const useTrip = (goalId: string, enabled: boolean) =>
  useQuery({ queryKey: ["goal-trip", goalId], queryFn: () => goalsApi.trip(goalId), enabled, staleTime: 30 * 60_000 });

/** Move a goal to another life area; Plans, Today and Insights refresh. */
export function useSetArea(goalId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (area: Area) => goalsApi.setArea(goalId, area),
    onSuccess: () => {
      for (const key of ["goals", "progress"]) client.invalidateQueries({ queryKey: [key] });
    },
  });
}

export function useCreateGoal() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (goal: GoalCreate) => goalsApi.create(goal),
    onSuccess: () => client.invalidateQueries({ queryKey: ["goals"] }),
  });
}

export function useUpdatePreferences() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (changes: Partial<Preferences>) => meApi.updatePreferences(changes),
    onSuccess: () => client.invalidateQueries({ queryKey: ["me"] }),
  });
}

export function useCalendarRange(start: Date, end: Date) {
  const key = [start.toISOString(), end.toISOString()];
  const items = useQuery({ queryKey: ["calendar", ...key], queryFn: () => calendarApi.items(start, end) });
  const freeSlots = useQuery({ queryKey: ["free-slots", ...key], queryFn: () => calendarApi.freeSlots(start, end) });
  return { items, freeSlots };
}

/** Anything that changes the calendar refreshes both the items and the free time. */
function useCalendarMutation<TArgs, TResult>(fn: (args: TArgs) => Promise<TResult>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSettled: () => {
      client.invalidateQueries({ queryKey: ["calendar"] });
      client.invalidateQueries({ queryKey: ["free-slots"] });
      client.invalidateQueries({ queryKey: ["progress"] });
    },
  });
}

export const useCreateEvent = () => useCalendarMutation((event: EventCreate) => eventsApi.create(event));

export const useUpdateEvent = () =>
  useCalendarMutation(({ id, changes }: { id: string; changes: EventUpdate }) => eventsApi.update(id, changes));

export const useDeleteEvent = () =>
  useCalendarMutation(({ id, which }: { id: string; which?: OccurrenceScope }) => eventsApi.remove(id, which));

export const useMoveSession = () =>
  useCalendarMutation(({ id, starts_at, ends_at }: { id: string; starts_at: string; ends_at: string }) =>
    sessionsApi.move(id, starts_at, ends_at),
  );

export const useMarkSession = () =>
  useCalendarMutation(({ id, mark }: { id: string; mark: SessionMark }) => sessionsApi.mark(id, mark));

export const usePlanChangeAction = () =>
  useCalendarMutation(({ id, action }: { id: string; action: PlanChangeAction }) => planChangesApi.act(id, action));
