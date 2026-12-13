// briefing.ts — The Home page's daily briefing, worked out from real data the app already has:
// progress per goal (GET /progress), today's calendar and free slots, and notifications.
// Called by: pages/HomePage.tsx.  Calls: nothing (pure).  Tested in: utils/briefing.test.ts.
// Only counting and sorting happens here; every minute and percentage comes from the backend skills.
import { sentenceCase } from "../content/areas";
import type { AppNotification, CalendarItem, FreeSlot, GoalProgress } from "../types/api";

export type Tone = "neutral" | "good" | "warning" | "danger" | "accent";

export interface Stat {
  label: string;
  value: string;
  sub: string;
  tone: Tone;
}

export interface DayEntry {
  id: string;
  time: string; // ISO start
  title: string;
  sub: string;
  state: "done" | "now" | "next" | "missed";
  goalId: string | null;
  isEvent: boolean;
}

export interface Attention {
  id: string;
  title: string;
  body: string;
  cta: string;
  to: string;
  tone: Tone;
}

export interface OnTrack {
  goalId: string;
  title: string;
  status: string;
  percent: number;
  tone: Tone;
}

const DAY_MS = 86_400_000;

export function greeting(now: Date): string {
  const h = now.getHours();
  if (h < 5) return "Good night";
  if (h < 12) return "Good morning";
  if (h < 17) return "Good afternoon";
  return "Good evening";
}

export function duration(minutes: number): string {
  const h = Math.floor(minutes / 60);
  const m = Math.round(minutes % 60);
  if (h === 0) return `${m}m`;
  return m === 0 ? `${h}h` : `${h}h ${m}m`;
}

const active = (goals: GoalProgress[]) => goals.filter((g) => g.pace !== "done");

const daysUntil = (iso: string, now: Date) => Math.ceil((new Date(iso).getTime() - now.getTime()) / DAY_MS);

function inDays(days: number): string {
  if (days <= 0) return "Today";
  if (days === 1) return "1 day";
  return `${days} days`;
}

/** The free time left today, from now on. */
export function freeLeftToday(slots: FreeSlot[], now: Date): { minutes: number; from: string | null } {
  let minutes = 0;
  let from: string | null = null;
  for (const slot of slots) {
    const start = Math.max(new Date(slot.starts_at).getTime(), now.getTime());
    const end = new Date(slot.ends_at).getTime();
    if (end <= start || new Date(slot.starts_at).toDateString() !== now.toDateString()) continue;
    minutes += Math.floor((end - start) / 60_000);
    from = from ?? new Date(start).toISOString();
  }
  return { minutes, from };
}

export function stats(goals: GoalProgress[], weekPlanned: number, weekDone: number, free: number, now: Date): Stat[] {
  const live = active(goals);
  const next = [...live].sort((a, b) => a.deadline.localeCompare(b.deadline))[0];
  const share = weekPlanned > 0 ? Math.floor((weekDone / weekPlanned) * 100) : null;
  return [
    {
      label: "Active goals",
      value: String(live.length),
      sub: live.length ? live.slice(0, 3).map((g) => sentenceCase(g.domain || g.title)).join(", ") : "Start one in the chat",
      tone: "neutral",
    },
    {
      label: "This week",
      value: share === null ? "–" : `${share}%`,
      sub: weekPlanned > 0 ? `${duration(weekDone)} of ${duration(weekPlanned)} done` : "Nothing planned yet",
      tone: share !== null && share >= 70 ? "good" : "neutral",
    },
    {
      label: "Next deadline",
      value: next ? inDays(daysUntil(next.deadline, now)) : "–",
      sub: next ? next.title : "No deadlines",
      tone: next && daysUntil(next.deadline, now) <= 7 ? "warning" : "neutral",
    },
    { label: "Free today", value: duration(free), sub: free > 0 ? "Left from now" : "Your day is full", tone: "neutral" },
  ];
}

export function dayTimeline(items: CalendarItem[], goals: GoalProgress[], now: Date): DayEntry[] {
  const titles = new Map(goals.map((g) => [g.goal_id, g.title]));
  return [...items]
    .filter((i) => new Date(i.starts_at).toDateString() === now.toDateString())
    .sort((a, b) => a.starts_at.localeCompare(b.starts_at))
    .map((i) => {
      const start = new Date(i.starts_at).getTime();
      const end = new Date(i.ends_at).getTime();
      const minutes = Math.round((end - start) / 60_000);
      let state: DayEntry["state"] = "next";
      if (i.status === "done" || i.status === "partial") state = "done";
      else if (i.status === "missed") state = "missed";
      else if (start <= now.getTime() && now.getTime() < end) state = "now";
      else if (end <= now.getTime()) state = i.item_type === "event" ? "done" : "missed";
      const goal = i.goal_id ? titles.get(i.goal_id) : undefined;
      return {
        id: `${i.item_type}-${i.id}-${i.starts_at}`,
        time: i.starts_at,
        title: i.title,
        sub: `${goal ?? (i.item_type === "event" ? "Event" : "Work session")} · ${duration(minutes)}`,
        state,
        goalId: i.goal_id ?? null,
        isEvent: i.item_type === "event",
      };
    });
}

export function attention(goals: GoalProgress[], notes: AppNotification[], now: Date): Attention[] {
  const out: Attention[] = [];
  for (const g of active(goals)) {
    const days = daysUntil(g.deadline, now);
    if (g.pace === "behind") {
      out.push({
        id: `behind-${g.goal_id}`,
        title: `${g.title} is behind`,
        body: `${duration(g.due_minutes)} should be done by now; ${duration(g.done_minutes)} is.`,
        cta: "See the plan",
        to: `/plans/${g.goal_id}`,
        tone: "accent",
      });
    }
    if (days >= 0 && days <= 7 && g.left_minutes > 0) {
      out.push({
        id: `due-${g.goal_id}`,
        title: `${g.title}: ${days <= 0 ? "due today" : `due in ${days} day${days === 1 ? "" : "s"}`}`,
        body: `${duration(g.left_minutes)} of work left.`,
        cta: "Open the goal",
        to: `/plans/${g.goal_id}`,
        tone: "warning",
      });
    }
  }
  for (const n of notes.filter((x) => !x.read_at).slice(0, 2)) {
    out.push({ id: `note-${n.id}`, title: n.title, body: n.body, cta: "Review in the calendar", to: "/calendar", tone: "danger" });
  }
  return out.slice(0, 4);
}

const PACE: Record<GoalProgress["pace"], { status: string; tone: Tone }> = {
  on_track: { status: "On track", tone: "good" },
  ahead: { status: "Ahead", tone: "good" },
  behind: { status: "Behind", tone: "warning" },
  not_started: { status: "Not started", tone: "neutral" },
  done: { status: "Done", tone: "good" },
};

export function onTrack(goals: GoalProgress[]): OnTrack[] {
  return active(goals)
    .slice(0, 4)
    .map((g) => ({ goalId: g.goal_id, title: g.title, percent: Math.floor(g.percent), ...PACE[g.pace] }));
}
