// pilotApi.ts — One function per backend endpoint. Split into <subject>Api.ts files as it grows.
// Called by: src/hooks/*.  Calls: apiClient.ts.

import type {
  Area,
  ReviewQueue,
  ReviewItem,
  ReviewStatus,
  FeedbackIn,
  SloReport,
  GoalStep,
  AccountDeleted,
  CalendarItem,
  EventCreate,
  EventCreated,
  EventUpdate,
  FreeSlot,
  Goal,
  GoalCreate,
  GoalEdit,
  GoalRevision,
  Me,
  OccurrenceScope,
  PlanChange,
  Trip,
  Preferences,
  SessionMark,
  SessionUpdated,
  FactCategory,
  Notifications,
  UserFact,
} from "../types/api";
import { apiDownload, apiRequest } from "./apiClient";

export const meApi = {
  get: () => apiRequest<Me>("/me"),
  acceptTerms: () => apiRequest<Me>("/me/accept-terms", { method: "POST" }),
  /** The name AIm calls the user (never an email: the server refuses one). */
  updateProfile: (display_name: string) => apiRequest<Me>("/me", { method: "PATCH", body: JSON.stringify({ display_name }) }),
  updatePreferences: (changes: Partial<Preferences>) =>
    apiRequest<Preferences>("/me/preferences", { method: "PUT", body: JSON.stringify(changes) }),
  /** Deletes the signed-in user and only their own data. `confirm` must be exactly "DELETE". */
  deleteAccount: (confirm: string) =>
    apiRequest<AccountDeleted>("/me/delete-account", { method: "POST", body: JSON.stringify({ confirm }) }),
  /** "Export my data": a ZIP of my goals, plans, calendar, memory facts, notes list and chats. */
  exportData: () => apiDownload("/me/export"),
  facts: () => apiRequest<UserFact[]>("/me/facts"),
  addFact: (fact: { key: string; value: string; category: FactCategory }) =>
    apiRequest<UserFact>("/me/facts", { method: "POST", body: JSON.stringify(fact) }),
  updateFact: (id: string, value: string) =>
    apiRequest<UserFact>(`/me/facts/${id}`, { method: "PATCH", body: JSON.stringify({ value }) }),
  deleteFact: (id: string) => apiRequest<void>(`/me/facts/${id}`, { method: "DELETE" }),
  notifications: () => apiRequest<Notifications>("/me/notifications"),
  /** One notification by id, or all of them when no id is given. */
  markRead: (id?: string) =>
    apiRequest<Notifications>(`/me/notifications/read${id ? `?id=${encodeURIComponent(id)}` : ""}`, { method: "POST" }),
};

export const goalsApi = {
  list: () => apiRequest<Goal[]>("/goals"),
  get: (goalId: string) => apiRequest<Goal>(`/goals/${goalId}`),
  create: (goal: GoalCreate) => apiRequest<Goal>("/goals", { method: "POST", body: JSON.stringify(goal) }),
  archive: (goalId: string) => apiRequest<Goal>(`/goals/${goalId}/archive`, { method: "POST" }),
  /** Move a personal goal to another life area. */
  setArea: (goalId: string, area: Area) =>
    apiRequest<Goal>(`/goals/${goalId}/area`, { method: "POST", body: JSON.stringify({ area }) }),
  steps: (goalId: string) => apiRequest<GoalStep[]>(`/goals/${goalId}/steps`),
  /** My upcoming sessions of the goal as an .ics file; `reminder` minutes before each (0 = none). */
  exportIcs: (goalId: string, reminder: number) => apiDownload(`/goals/${goalId}/export.ics?reminder=${reminder}`),
  /** Preview a change to a booked plan; nothing changes until it is approved. */
  proposeEdit: (goalId: string, edit: GoalEdit) =>
    apiRequest<GoalRevision>(`/goals/${goalId}/edits`, { method: "POST", body: JSON.stringify(edit) }),
  revisions: (goalId: string) => apiRequest<GoalRevision[]>(`/goals/${goalId}/revisions`),
  /** Re-plans that moved this plan's sessions, newest first (the plan page's Changes tab). */
  replans: (goalId: string) => apiRequest<PlanChange[]>(`/goals/${goalId}/replans`),
  /** A travel plan's map pins, weather per day and local money (null for other plans). */
  trip: (goalId: string) => apiRequest<Trip | null>(`/goals/${goalId}/trip`),
  actOnRevision: (revisionId: string, action: PlanChangeAction) =>
    apiRequest<GoalRevision>(`/goal-revisions/${revisionId}/${action}`, { method: "POST" }),
};

export const eventsApi = {
  create: (event: EventCreate) => apiRequest<EventCreated>("/events", { method: "POST", body: JSON.stringify(event) }),
  update: (eventId: string, changes: EventUpdate) =>
    apiRequest<EventCreated>(`/events/${eventId}`, { method: "PATCH", body: JSON.stringify(changes) }),
  /** For a repeating event, pass `which` to delete only one occurrence (scope "this"). */
  remove: (eventId: string, which?: OccurrenceScope) =>
    apiRequest<void>(
      `/events/${eventId}${
        which ? `?occurrence_start=${encodeURIComponent(which.occurrence_start)}&scope=${which.scope}` : ""
      }`,
      { method: "DELETE" },
    ),
};

const range = (start: Date, end: Date) =>
  `start=${encodeURIComponent(start.toISOString())}&end=${encodeURIComponent(end.toISOString())}`;

export const calendarApi = {
  items: (start: Date, end: Date) => apiRequest<CalendarItem[]>(`/calendar?${range(start, end)}`),
  freeSlots: (start: Date, end: Date) => apiRequest<FreeSlot[]>(`/calendar/free-slots?${range(start, end)}`),
};

export const sessionsApi = {
  move: (sessionId: string, starts_at: string, ends_at: string) =>
    apiRequest<SessionUpdated>(`/sessions/${sessionId}`, { method: "PATCH", body: JSON.stringify({ starts_at, ends_at }) }),
  mark: (sessionId: string, mark: SessionMark) =>
    apiRequest<SessionUpdated>(`/sessions/${sessionId}/mark`, { method: "POST", body: JSON.stringify(mark) }),
};

export type PlanChangeAction = "approve" | "reject" | "undo";

export const planChangesApi = {
  act: (changeId: string, action: PlanChangeAction) =>
    apiRequest<PlanChange>(`/plan-changes/${changeId}/${action}`, { method: "POST" }),
};

export const adminApi = {
  sloReport: () => apiRequest<{ report: SloReport | null }>("/admin/slo-report").then((r) => r.report),
  reviewQueue: (status?: ReviewStatus) =>
    apiRequest<ReviewQueue>(`/admin/review-queue${status ? `?status=${status}` : ""}`),
  act: (itemId: string, action: "resolve" | "escalate", note: string) =>
    apiRequest<ReviewItem>(`/admin/review-items/${itemId}/${action}`, { method: "POST", body: JSON.stringify({ note }) }),
};

export const feedbackApi = {
  send: (feedback: FeedbackIn) =>
    apiRequest<{ id: string; rating: string }>("/feedback", { method: "POST", body: JSON.stringify(feedback) }),
};
