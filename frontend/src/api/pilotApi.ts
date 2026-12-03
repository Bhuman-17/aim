// pilotApi.ts — One function per backend endpoint (Day 1). Split into <subject>Api.ts files as it grows.
// Called by: src/hooks/*.  Calls: apiClient.ts.

import type { CalendarEvent, CalendarItem, Clash, EventCreate, FreeSlot, Goal, GoalCreate, Me, Preferences } from "../types/api";
import { apiRequest } from "./apiClient";

export const meApi = {
  get: () => apiRequest<Me>("/me"),
  acceptTerms: () => apiRequest<Me>("/me/accept-terms", { method: "POST" }),
  updatePreferences: (changes: Partial<Preferences>) =>
    apiRequest<Preferences>("/me/preferences", { method: "PUT", body: JSON.stringify(changes) }),
};

export const goalsApi = {
  list: () => apiRequest<Goal[]>("/goals"),
  create: (goal: GoalCreate) => apiRequest<Goal>("/goals", { method: "POST", body: JSON.stringify(goal) }),
  archive: (goalId: string) => apiRequest<Goal>(`/goals/${goalId}/archive`, { method: "POST" }),
};

export const eventsApi = {
  create: (event: EventCreate) =>
    apiRequest<{ event: CalendarEvent; clashes: Clash[] }>("/events", { method: "POST", body: JSON.stringify(event) }),
  remove: (eventId: string) => apiRequest<void>(`/events/${eventId}`, { method: "DELETE" }),
};

const range = (start: Date, end: Date) =>
  `start=${encodeURIComponent(start.toISOString())}&end=${encodeURIComponent(end.toISOString())}`;

export const calendarApi = {
  items: (start: Date, end: Date) => apiRequest<CalendarItem[]>(`/calendar?${range(start, end)}`),
  freeSlots: (start: Date, end: Date) => apiRequest<FreeSlot[]>(`/calendar/free-slots?${range(start, end)}`),
};
