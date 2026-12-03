// usePilotData.ts — Data hooks: fetch, cache and refresh backend data with TanStack Query.
// Called by: pages.  Calls: api/pilotApi.ts.
// After a change (new goal, new event) we "invalidate" the related queries so screens refresh.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { calendarApi, eventsApi, goalsApi, meApi } from "../api/pilotApi";
import type { EventCreate, GoalCreate, Preferences } from "../types/api";

export const useMe = () => useQuery({ queryKey: ["me"], queryFn: meApi.get });

export function useAcceptTerms() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: meApi.acceptTerms,
    onSuccess: (me) => client.setQueryData(["me"], me),
  });
}

export const useGoals = () => useQuery({ queryKey: ["goals"], queryFn: goalsApi.list });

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

export function useCreateEvent() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (event: EventCreate) => eventsApi.create(event),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["calendar"] });
      client.invalidateQueries({ queryKey: ["free-slots"] });
    },
  });
}
