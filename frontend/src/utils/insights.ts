// insights.ts — Words and layout for the Insights page from the backend numbers (GET /progress): the
// "this week in one line" sentence, the four KPI cards, the heatmap grid and the 30-day deadlines.
// Nothing here invents a number: it counts, sorts and formats what the backend sent.
// Called by: pages/DashboardPage.tsx, components/insights/InsightsParts.tsx.  Tested in: utils/insights.test.ts.
import type { Area, Checkin, GoalProgress, Progress } from "../types/api";

const DAY = 86_400_000;
const hours = (min: number) => `${Number((min / 60).toFixed(1))} h`;
/** A calendar day as a number: "YYYY-MM-DD" as written, a full timestamp by its local date. */
const dayMs = (iso: string) => {
  if (iso.length > 10) {
    const t = new Date(iso);
    return Date.UTC(t.getFullYear(), t.getMonth(), t.getDate());
  }
  const [y, m, d] = iso.split("-").map(Number);
  return Date.UTC(y, m - 1, d);
};

const active = (goals: GoalProgress[]) => goals.filter((g) => g.pace !== "done" || g.sessions_left > 0);

/** "Office took 58% of your planned time and Fitness slipped. Crack GATE is 11 points behind; Run a 5K is on track." */
export function weekLine(p: Progress, name: (a: Area) => string): string {
  const parts: string[] = [];
  if (p.balance) {
    parts.push(`${name(p.balance.busy_area)} took ${p.balance.busy_share}% of your planned time and ${name(p.balance.slipping_area)} slipped.`);
  }
  const goals = active(p.goals);
  const said = goals.slice(0, 3).map((g) => {
    const pts = g.points_behind ?? 0;
    if (g.pace === "behind") return pts > 0 ? `${g.title} is ${pts} points behind` : `${g.title} is a little behind`;
    if (g.pace === "ahead" || pts < 0) return `${g.title} is ahead`;
    if (g.pace === "not_started") return `${g.title} hasn't started yet`;
    return `${g.title} is on track`;
  });
  if (said.length) parts.push(`${said.join("; ")}.`);
  if (!parts.length) return "Nothing planned yet. Make a plan and your week shows up here.";
  return parts.join(" ");
}

export interface Kpi {
  label: string;
  value: string;
  sub: string;
  tone: "good" | "warning" | "neutral";
}

export function kpis(p: Progress): Kpi[] {
  const done = p.week_sessions_done ?? 0;
  const due = p.week_sessions_due ?? 0;
  const thisWeek = p.weeks.at(-1);
  const lastWeek = p.weeks.at(-2);
  const diff = thisWeek && lastWeek ? thisWeek.actual - lastWeek.actual : null;
  const planned = active(p.goals).filter((g) => g.pace !== "not_started");
  const behind = planned.filter((g) => g.pace === "behind").length;
  const streak = p.streak ?? 0;
  return [
    {
      label: "Sessions done",
      value: `${done} / ${due}`,
      sub: due ? `This week · ${Math.round((100 * done) / due)}%` : "This week · none due yet",
      tone: due && done / due >= 0.75 ? "good" : due ? "warning" : "neutral",
    },
    {
      label: "Hours focused",
      value: hours(thisWeek?.actual ?? 0),
      sub: diff === null ? "This week" : `${diff >= 0 ? "+" : "−"}${hours(Math.abs(diff))} vs last week`,
      tone: diff !== null && diff >= 0 ? "good" : "neutral",
    },
    {
      label: "Plans on track",
      value: `${planned.length - behind} of ${planned.length}`,
      sub: behind ? `${behind} behind` : planned.length ? "All on track" : "No plan started yet",
      tone: behind ? "warning" : "good",
    },
    {
      label: "Streak",
      value: `${streak} day${streak === 1 ? "" : "s"}`,
      sub: `Best: ${p.best_streak ?? streak} days`,
      tone: "neutral",
    },
  ];
}

/** 0 = nothing done, 1–3 = more minutes (shades for the heatmap). */
export const heatLevel = (minutes: number) => (minutes <= 0 ? 0 : minutes < 30 ? 1 : minutes < 60 ? 2 : 3);

/** The heatmap as week columns (Monday first): null pads the days before the first one. */
export function heatWeeks(days: { day: string; minutes: number }[]): ({ day: string; minutes: number } | null)[][] {
  if (!days.length) return [];
  const first = new Date(dayMs(days[0].day));
  const pad = (first.getUTCDay() + 6) % 7; // Monday = 0
  const cells = [...Array<null>(pad).fill(null), ...days];
  const weeks = [];
  for (let i = 0; i < cells.length; i += 7) weeks.push(cells.slice(i, i + 7));
  return weeks;
}

/** Plans whose deadline falls in the next 30 days, soonest first, with "in 5 days". */
export function deadlines(goals: GoalProgress[], today: Date): { goal: GoalProgress; inDays: number }[] {
  const t = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate());
  return goals
    .map((goal) => ({ goal, inDays: Math.round((dayMs(goal.deadline) - t) / DAY) }))
    .filter((d) => d.inDays >= 0 && d.inDays <= 30 && d.goal.pace !== "done")
    .sort((a, b) => a.inDays - b.inDays);
}

/** The Sunday check-in in one or two sentences: "9 of 11 sessions done, 14 h of 18 h. Best day: Tuesday. Fitness slipped." */
export function checkinLine(c: Checkin, name: (a: Area) => string): string {
  const h = (m: number) => `${Number((m / 60).toFixed(1))} h`;
  const parts = [`${c.sessions_done} of ${c.sessions_total} sessions done, ${h(c.done_minutes)} of ${h(c.planned_minutes)} planned.`];
  if (c.best_day) {
    const [y, m, d] = c.best_day.split("-").map(Number);
    parts.push(`Best day: ${new Date(y, m - 1, d).toLocaleDateString(undefined, { weekday: "long" })}.`);
  }
  if (c.strongest_area) parts.push(`${name(c.strongest_area)} went best.`);
  if (c.weakest_area) parts.push(`${name(c.weakest_area)} slipped${c.sessions_missed ? `: ${c.sessions_missed} missed` : ""}.`);
  return parts.join(" ");
}
