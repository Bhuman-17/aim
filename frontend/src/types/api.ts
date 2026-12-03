// api.ts — TypeScript shapes matching the backend schemas (backend/app/schemas/*.py).
// Keep field names identical to the Python side so data passes through unchanged.

export type GoalType = "study" | "project" | "work" | "trip" | "personal";
export type Priority = "low" | "medium" | "high";
export type Importance = "flexible" | "normal" | "critical";

export interface Goal {
  id: string;
  space_id: string;
  goal_type: GoalType;
  title: string;
  deadline: string;
  priority: Priority;
  importance: Importance;
  priority_score: number | null;
  status: "draft" | "planned" | "done" | "archived";
  created_at: string;
}

export interface GoalCreate {
  title: string;
  goal_type: GoalType;
  deadline: string; // ISO with time zone
  priority?: Priority;
  importance?: Importance;
}

export interface Space {
  id: string;
  kind: "personal" | "team";
  name: string;
}

export interface Preferences {
  day_start: string;
  day_end: string;
  work_weekdays: number[];
  focus_level: "low" | "medium" | "high";
  max_sessions_per_day: number;
  approval_mode: "ask" | "auto";
}

export interface Me {
  id: string;
  display_name: string | null;
  email: string | null;
  timezone: string;
  spaces: Space[];
  preferences: Preferences;
}

export interface EventCreate {
  title: string;
  starts_at: string;
  ends_at: string;
  kind?: "fixed" | "flexible";
  recurrence?: string | null;
}

export interface CalendarEvent {
  id: string;
  space_id: string;
  title: string;
  starts_at: string;
  ends_at: string;
  kind: "fixed" | "flexible";
  recurrence: string | null;
  source: "manual" | "chat" | "google";
}

export interface Clash {
  session_id: string;
  step_id: string;
  starts_at: string;
  ends_at: string;
  action: "move" | "shorten" | "keep";
  minutes_done: number;
}

export interface CalendarItem {
  item_type: "event" | "work_session";
  id: string;
  title: string;
  starts_at: string;
  ends_at: string;
  kind: string;
  status: string | null;
}

export interface FreeSlot {
  starts_at: string;
  ends_at: string;
  minutes: number;
}
