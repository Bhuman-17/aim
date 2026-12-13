// api.ts — TypeScript shapes matching the backend schemas (backend/app/schemas/*.py).
// Keep field names identical to the Python side so data passes through unchanged.

export type GoalType = "study" | "project" | "work" | "trip" | "personal";
export type Priority = "low" | "medium" | "high";
export type Importance = "flexible" | "normal" | "critical";
export type PlanShape = "effort" | "countdown" | "routine" | "itinerary";

export interface Goal {
  id: string;
  space_id: string;
  goal_type: GoalType | null;
  domain: string | null;
  plan_shape: PlanShape;
  title: string;
  deadline: string;
  priority: Priority;
  importance: Importance;
  priority_score: number | null;
  status: "draft" | "planned" | "done" | "archived";
  created_at: string;
  links?: PlanLink[]; // "Book and do", saved with the goal when the plan was approved
  budget?: PlanBudget | null;
  area?: Area | null; // life area (personal goals); null for a team goal
}

/** A travel plan's extras (GET /goals/{id}/trip, backend services/trip_service.py). */
export interface TripPin {
  n: number; // the day number on the pin
  title: string;
  place: string;
  lat: number;
  lon: number;
}
export interface TripDay {
  position: number;
  title: string;
  date: string | null; // YYYY-MM-DD
  weather: { max: number; min: number; rain: number | null } | null; // Open-Meteo, °C and %
}
export interface TripMoney {
  code: string; // local currency, ISO 4217
  inr_per_unit: number; // Frankfurter, on `date`
  date: string;
  budget_inr: number | null;
  budget_local: number | null;
}
export interface Trip {
  place: string | null;
  found: boolean;
  lat: number | null;
  lon: number | null;
  pins: TripPin[];
  days: TripDay[];
  forecast_note: string | null;
  money: TripMoney | null;
}

/** The six life areas (backend skills/life_areas.py). */
export type Area = "office" | "learning" | "travel" | "fitness" | "family" | "personal";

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
  autonomy: Autonomy;
  // Reminders (migration 0014, backend jobs/reminders.py)
  reminders_on: boolean;
  reminder_minutes: number; // 5 | 10 | 15 | 30 | 60
  deadline_days: number; // 1-14
  at_risk_alerts: boolean;
  quiet_start: string | null; // "22:00"; both or neither
  quiet_end: string | null;
  briefing_email: boolean; // opt-in daily email
  briefing_hour: number; // 0-23, local time
  area_names?: Partial<Record<Area, string>>; // the user's own names for life areas
  weekly_email?: boolean; // the Sunday check-in by email (opt-in, off by default)
}

/** How much AIm may do on its own (skills/autonomy.py). */
export type Autonomy = "assistant" | "copilot" | "autopilot";

export interface AppNotification {
  id: string;
  kind: "autopilot_moved" | "plan_change" | "info" | "session_soon" | "deadline_soon" | "goal_at_risk";
  title: string;
  body: string;
  link?: string | null; // where it opens in the app
  plan_change_id: string | null;
  read_at: string | null;
  created_at: string;
}

export interface Notifications {
  unread: number;
  items: AppNotification[];
}

export interface Me {
  id: string;
  display_name: string | null; // never an email (backend skills/display_name.py)
  needs_name?: boolean; // ask "What should AIm call you?" once
  email: string | null;
  timezone: string;
  terms_accepted_at: string | null; // null = show the consent screen first
  spaces: Space[];
  preferences: Preferences;
  roles?: string[];
  is_admin?: boolean;
  is_reviewer?: boolean;
  voice_enabled?: boolean; // show "Talk to AIm" (server flag ELEVENLABS_ENABLED)
  teams_enabled?: boolean; // show Teams (server flag TEAMS_ENABLED; hidden in v2)
}

export type FactCategory = "home" | "schedule" | "preference" | "people" | "work_study" | "health" | "other";

/** One thing AIm remembers about the user (GET /me/facts). */
export interface UserFact {
  id: string;
  key: string;
  value: string;
  category: FactCategory;
  source: "chat" | "user";
  updated_at: string;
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

// ----- Re-planning (Day 3): backend/app/schemas/replan_schemas.py -----

export interface TimeRange {
  starts_at: string;
  ends_at: string;
}

export interface PlanChangeItem {
  session_id: string;
  title: string;
  action: "move" | "shorten" | "keep" | "rebook";
  before: TimeRange;
  kept: TimeRange | null;
  new: TimeRange[];
  minutes_done: number;
  unplaced_minutes: number;
  /** It now comes after the next step starts (replanner rule 3c). */
  order_relaxed?: boolean;
}

export interface PlanChange {
  id: string;
  status: "proposed" | "applied" | "rejected" | "undone";
  reason: string;
  items: PlanChangeItem[];
  fits: boolean;
  leftover_minutes: number;
  created_at?: string | null; // when it was proposed
}

/** Moving or deleting a repeating event: only the occurrence that starts at `occurrence_start`, or all. */
export interface OccurrenceScope {
  occurrence_start: string;
  scope: "this" | "all";
}

export type EventUpdate = Partial<EventCreate> & Partial<OccurrenceScope>;

export interface EventCreated {
  event: CalendarEvent;
  clashes: Clash[];
  plan_change: PlanChange | null;
}

export interface WorkSession {
  id: string;
  step_id: string;
  starts_at: string;
  ends_at: string;
  status: "planned" | "done" | "partial" | "missed";
  actual_minutes: number | null;
  is_pinned: boolean;
}

export interface SessionUpdated {
  session: WorkSession;
  plan_change: PlanChange | null;
}

export interface SessionMark {
  status: "done" | "partial" | "missed";
  actual_minutes?: number | null;
}

export interface CalendarItem {
  item_type: "event" | "work_session";
  id: string;
  title: string;
  starts_at: string;
  ends_at: string;
  kind: string;
  status: string | null;
  recurring: boolean;
  is_pinned: boolean;
  goal_id?: string | null; // work sessions only: the goal of the session's step
}

export interface FreeSlot {
  starts_at: string;
  ends_at: string;
  minutes: number;
}

// ----- Chat (Day 2): backend/app/schemas/chat_schemas.py and services/chat_service.py -----

export interface QuestionOption {
  label: string;
  value: string;
}

export interface Question {
  id: string;
  text: string;
  kind: "choice" | "date";
  options: QuestionOption[];
  allow_free_text: boolean;
  multi_select?: boolean; // several options can apply: the answer is sent comma-separated
}

/** An "I assumed..." chip with round 1's questions (backend skills/assumptions.py); edit = answer "assumed_<key>". */
export interface AssumedChip {
  key: string;
  label: string;
  value: string;
  source: "memory" | "default";
}

/** What comes with a questions card besides the questions. */
export interface QuestionMeta {
  assumed: AssumedChip[];
  optional: boolean; // the optional extras: "Answer N more" / "Skip, it's fine"
}

/** GET /goals/{id}/steps: one step of the plan with its source. */
export interface GoalStep {
  id: string;
  position: number;
  title: string;
  description: string | null;
  est_minutes: number;
  status: string;
  source_ref: SourceRef | null;
}

/** POST /goals/{id}/edits: what to change in a booked plan. Anything left out stays as it is. */
export interface GoalStepEdit {
  id?: string; // none = a new step (then est_minutes is needed)
  title: string;
  est_minutes?: number;
}

export interface GoalEdit {
  title?: string;
  deadline?: string; // YYYY-MM-DD
  hours_per_day?: number;
  budget_total_inr?: number;
  steps?: GoalStepEdit[];
}

/** A change to a booked plan: the preview, then applied / rejected / undone. */
export interface GoalRevision {
  id: string;
  goal_id: string;
  source: "page" | "chat";
  status: "proposed" | "applied" | "rejected" | "undone";
  summary: string[];
  fits: boolean;
  needed_minutes: number;
  available_minutes: number;
  leftover_minutes: number;
  sessions: { step_title: string; starts_at: string; ends_at: string }[];
  created_at: string;
  can_undo: boolean;
}

export interface SourceRef {
  kind: "url" | "document";
  url?: string;
  title?: string;
  document_id?: string; // kind "document": one of the user's uploaded notes
  page?: number;
}

/** An uploaded PDF ("your notes"), searched by the chat with page citations. */
export interface NoteDocument {
  id: string;
  title: string;
  filename: string;
  page_count: number;
  size_bytes: number;
  goal_id: string | null;
  chunk_count: number;
  created_at: string;
  has_file?: boolean; // the original PDF is kept (R2), so its citations can open it
  note?: string | null; // upload only: why the PDF itself couldn't be kept
  relevance?: UploadRelevance | null; // upload to a plan only
}

/** Upload to a plan: does the file belong to it? Not relevant -> it was kept in the Library. */
export interface UploadRelevance {
  relevant: boolean;
  about: string; // what the file seems to be ("a salary slip from March")
  goal_id: string;
  goal_title: string;
}

/** A short-lived signed link to your own kept PDF. */
export interface NoteFileLink {
  url: string;
  expires_in: number;
}

export interface PreviewStep {
  position: number;
  title: string;
  description: string;
  est_minutes: number;
  optional: boolean;
  source_ref: SourceRef | null;
  latest_by: string | null;
  image?: PlanImage | null; // an itinerary's day card photo (Unsplash), when there is one
}

export interface PreviewSession {
  step_position: number;
  title: string;
  starts_at: string;
  ends_at: string;
}

/** A day of a trip on its real date (an all-day entry once approved). */
export interface PlanTripDay {
  step_position: number;
  title: string;
  day: string; // YYYY-MM-DD
}

export interface PlanPreview {
  title: string;
  domain: string;
  plan_shape: PlanShape;
  summary: string;
  steps: PreviewStep[];
  sessions: PreviewSession[];
  trip_days?: PlanTripDay[];
  fits: boolean;
  needed_minutes: number;
  available_minutes: number;
  leftover_minutes: number;
  options: ("more_time" | "later_date" | "drop_optional")[];
  ends_on: string;
  care_area: "health" | "money" | "legal" | null;
  care_note: string | null;
  notes?: string[]; // fixed notes from the backend (injury rest, monthly saving, "can't book or pay")
  disclaimer: string;
  flags: string[];
  feasibility?: Feasibility | null;
  links?: PlanLink[]; // "Book and do" (skills/link_builder.py)
  budget?: PlanBudget | null; // the user's own budget, split by skills/budget.py
  image?: PlanImage | null;
  /** Shown straight from the Planner while the Critic checks it: Approve waits for the checked plan. */
  checking?: boolean;
  /** The Critic's fix-up pass changed some steps before you approve. */
  improved?: boolean;
}

export interface Feasibility {
  label: "realistic" | "at_risk" | "unrealistic";
  reasons: string[];
  fix: string | null;
  wellbeing: string | null;
}

export interface PlanLink {
  kind: string; // flight | train | bus | hotel | visa | tickets | resource
  label: string;
  url: string;
  source: string; // "template" or "search: <query>"
}

export interface PlanBudget {
  total_inr: number;
  per_person: boolean;
  lines: { label: string; percent: number; amount_inr: number }[];
}

export interface PlanImage {
  url: string;
  alt: string;
  source: string; // unsplash | illustration
  credit_name: string | null;
  credit_url: string | null;
  fallback_url?: string | null; // illustration to show if the photo fails to load
}

export interface PickedUpFact {
  key: string;
  value: string;
}

/** GET /chat/{thread_id}: the conversation so far, for showing it again after a page refresh. */
export interface ChatHistory {
  thread_id: string;
  lines: { role: "user" | "assistant"; text: string }[];
  questions: Question[] | null;
  round: number;
  assumed?: AssumedChip[];
  optional?: boolean;
  plan: PlanPreview | null;
  goal_id: string | null;
  picked_up?: PickedUpFact[];
  title?: string | null; // the chat's title (migration 0016)
  items?: ChatItem[]; // the full transcript in order, when it was recorded
}

/** One thing the chat showed (GET /chat/{id} items): what to draw again when the chat reopens. */
export interface ChatItem {
  kind: "user" | "assistant" | "questions" | "answers" | "plan" | "plan_change" | "picked_up" | "booked";
  payload: Record<string, unknown>;
  at: string;
}

/** One past chat (GET /chats). */
export interface ChatSummary {
  thread_id: string;
  title: string;
  title_source: "auto" | "user";
  goal_id: string | null;
  created_at: string;
  updated_at: string;
}

export type ChatEvent =
  | { event: "status"; data: { step: string } }
  | { event: "message"; data: { text: string } }
  | { event: "questions"; data: { questions: Question[]; round: number; assumed?: AssumedChip[]; optional?: boolean } }
  | { event: "plan"; data: PlanPreview }
  | { event: "plan_withdrawn"; data: Record<string, never> } // the safety check found something: hide the early plan
  | { event: "picked_up"; data: { facts: PickedUpFact[] } }
  | { event: "plan_change"; data: PlanChange }
  | { event: "done"; data: { thread_id: string; goal_id: string | null } }
  | { event: "error"; data: { message: string } };

export type ResumeBody = { answers: Record<string, string> } | { approve: true } | { feedback: string };

// ---- Progress (Day 5) ----
export type Pace = "not_started" | "on_track" | "ahead" | "behind" | "done";

export interface BurnPoint {
  day: string; // YYYY-MM-DD
  ideal: number; // minutes left on the ideal line
  actual: number | null; // minutes left; null after today
}

export interface WeekBar {
  week_start: string;
  planned: number;
  actual: number;
}

export interface StepProgress {
  position: number;
  title: string;
  est_minutes: number;
  done_minutes: number;
  percent: number;
}

export interface GoalProgress {
  goal_id: string;
  title: string;
  domain: string | null;
  plan_shape: PlanShape;
  deadline: string;
  total_minutes: number;
  done_minutes: number;
  left_minutes: number;
  percent: number;
  due_minutes: number;
  pace: Pace;
  sessions_done: number;
  sessions_missed: number;
  sessions_left: number;
  next_session: string | null;
  burndown: BurnPoint[];
  weeks: WeekBar[];
  steps: StepProgress[];
  area?: Area | null;
  start?: string | null; // the plan's first day (YYYY-MM-DD)
  forecast_finish?: string | null; // at the pace so far (YYYY-MM-DD); null before any work or when done
  at_risk?: boolean; // a trip whose preparation can't finish before the trip ends
  points_behind?: number; // % points behind (+) or ahead (-) of the ideal line today
  can_catch_up?: boolean; // missed work that "Preview a catch-up" can re-book
}

export interface AreaWeek {
  area: Area;
  planned_minutes: number;
  done_minutes: number;
  due_minutes: number;
}

export interface Balance {
  busy_area: Area;
  busy_share: number;
  slipping_area: Area;
  slipping_done: number;
  slipping_due: number;
  can_fix: boolean;
}

export interface Progress {
  goals: GoalProgress[];
  weeks: WeekBar[];
  areas?: AreaWeek[]; // this week, per life area
  balance?: Balance | null;
  days?: { day: string; minutes: number }[]; // last 12 weeks
  streak?: number;
  best_streak?: number; // longest run in the last 12 weeks
  week_sessions_done?: number; // this week, done or partly done
  week_sessions_due?: number; // this week, sessions whose start has passed
  checkin?: Checkin | null; // Sunday to Tuesday: the week's check-in (skills/weekly_checkin.py)
}

export interface Checkin {
  week_start: string;
  week_end: string;
  planned_minutes: number;
  done_minutes: number;
  sessions_done: number;
  sessions_missed: number;
  sessions_total: number;
  best_day: string | null;
  best_day_minutes: number;
  areas: { area: Area; planned_minutes: number; done_minutes: number }[];
  strongest_area: Area | null;
  weakest_area: Area | null;
}

// ---- Teams-lite (Day 6) ----
export type TeamRole = "owner" | "lead" | "member" | "viewer";

export interface Team {
  id: string;
  name: string;
  role: TeamRole;
  member_count: number;
}

export interface TeamMember {
  user_id: string;
  name: string;
  email: string | null;
  role: TeamRole;
  is_me: boolean;
}

export interface TeamInvite {
  id: string;
  email: string;
  role: TeamRole;
  expires_at: string;
  sent?: boolean | null; // only right after inviting
  link?: string | null; // only right after inviting
}

export interface TeamStep {
  id: string;
  position: number;
  title: string;
  est_minutes: number;
  assignee_id: string | null;
}

export interface TeamGoal {
  id: string;
  title: string;
  deadline: string;
  status: string;
  shared_by: string; // the user who shared it (its creator): they or the owner may unshare it
  steps: TeamStep[];
}

export interface Workload {
  user_id: string | null; // null = not assigned yet
  name: string;
  steps: number;
  estimate_minutes: number;
  booked_minutes: number;
  done_minutes: number;
}

export interface TeamDetail {
  id: string;
  name: string;
  my_role: TeamRole;
  members: TeamMember[];
  invitations: TeamInvite[];
  goals: TeamGoal[];
  workload: Workload[];
}

export interface CommonSlot {
  starts_at: string;
  ends_at: string;
  minutes: number;
}

/** DELETE /teams/{id}: every shared goal went back to its creator; nothing personal was deleted. */
export interface TeamDeleted {
  team_id: string;
  moved_sessions: number;
}

/** DELETE /teams/{id}/goals/{goal}: the goal, its steps and its sessions stay, now in the creator's space. */
export interface GoalUnshared {
  goal_id: string;
  moved_sessions: number;
}

export interface StepAssigned {
  step_id: string;
  assignee_id: string | null;
  moved_sessions: number;
  clashing_sessions: number;
}

// ---- Delete my account (migration 0008) ----
export interface AccountDeleted {
  teams_deleted: number; // teams I owned, deleted like "Delete team"
  teams_left: number; // teams I was in, left like "Leave team"
}

// ---- Operations (admin-aim / reviewer-aim) ----
export type SloStatus = "PASS" | "LIMITED" | "FAIL" | "BLOCKED";

export interface SloEntry {
  label: string;
  group: string;
  kind: "rate" | "zero" | "max_rate" | "seconds" | string;
  target: number;
  measured: number;
  value: number | null;
  display: string | null;
  status: SloStatus;
  failing: string[];
  note?: string | null; // why a row is BLOCKED
}

/** GET /admin/slo-report → {report}: the latest evaluation run (evaluation/run_evals.py), null before the first.
 *  The backend normalises every report (services/admin_service.py), so every field below is present. */
export interface SloReport {
  run: string;
  finished: string;
  commit: string;
  models: Record<string, string>;
  cost: {
    spent_usd: number;
    cap_usd: number;
    calls: number;
    tokens: Record<string, { input: number; cached: number; output: number; calls: number }>;
  };
  slo: Record<string, SloEntry>;
  counts: Record<SloStatus, number>;
  judge_agreement: number | null;
}

/** GET /admin/review-queue: failed eval items for a reviewer. */
export type ReviewStatus = "open" | "escalated" | "resolved";

/** One thing for a reviewer to look at (backend services/review_service.py). */
export interface ReviewItem {
  id: string;
  source: "feedback" | "safety" | "eval";
  category: string; // plan | answer | refusal | "refuse: exam_cheating" | "G005: escalation_recall"
  summary: string; // what the user shared, or the eval reasons; empty for a refusal (no text is ever kept)
  user_note: string;
  status: ReviewStatus;
  note: string; // the reviewer's note
  created_at: string;
  updated_at: string;
}

export interface ReviewQueue {
  run: string | null; // the eval run the eval items come from
  counts: Record<ReviewStatus, number>;
  items: ReviewItem[];
}

export interface FeedbackIn {
  kind: "plan" | "answer";
  rating: "up" | "down";
  excerpt?: string; // only with a 👎: what the user agreed to share
  note?: string;
}
