// insights.test.ts — The one-line summary, KPI cards, heatmap layout and the 30-day deadlines.
import { expect, test } from "vitest";
import type { GoalProgress, Progress } from "../types/api";
import { deadlines, heatLevel, heatWeeks, kpis, weekLine } from "./insights";

const g = (title: string, extra: Partial<GoalProgress> = {}): GoalProgress => ({
  goal_id: title, title, domain: null, plan_shape: "effort", deadline: "2026-12-20", total_minutes: 600, done_minutes: 100,
  left_minutes: 500, percent: 17, due_minutes: 200, pace: "on_track", sessions_done: 1, sessions_missed: 0, sessions_left: 4,
  next_session: null, burndown: [], weeks: [], steps: [], ...extra,
});
const name = (a: string) => a[0].toUpperCase() + a.slice(1);

test("one line names the busy area, the slipping one and each plan", () => {
  const p: Progress = {
    goals: [g("GATE", { pace: "behind", points_behind: 11 }), g("Dubai")],
    weeks: [],
    balance: { busy_area: "office", busy_share: 58, slipping_area: "fitness", slipping_done: 30, slipping_due: 90, can_fix: true },
  };
  expect(weekLine(p, name)).toBe("Office took 58% of your planned time and Fitness slipped. GATE is 11 points behind; Dubai is on track.");
  expect(weekLine({ goals: [], weeks: [] }, name)).toMatch(/^Nothing planned yet/);
});

test("KPI cards count from the backend numbers", () => {
  const cards = kpis({
    goals: [g("A", { pace: "behind" }), g("B"), g("C", { pace: "not_started" })],
    weeks: [{ week_start: "2026-11-30", planned: 300, actual: 300 }, { week_start: "2026-12-07", planned: 300, actual: 120 }],
    week_sessions_done: 2, week_sessions_due: 4, streak: 1, best_streak: 6,
  });
  expect(cards.map((c) => c.value)).toEqual(["2 / 4", "2 h", "1 of 2", "1 day"]);
  expect(cards[1].sub).toBe("−3 h vs last week");
  expect(cards[3].sub).toBe("Best: 6 days");
});

test("heatmap columns start on Monday; shades by minutes", () => {
  const weeks = heatWeeks([{ day: "2026-12-09", minutes: 10 }, { day: "2026-12-10", minutes: 70 }]); // Wed, Thu
  expect(weeks[0].slice(0, 2)).toEqual([null, null]);
  expect(weeks[0][2]?.day).toBe("2026-12-09");
  expect([0, 10, 45, 90].map(heatLevel)).toEqual([0, 1, 2, 3]);
});

test("deadlines in the next 30 days, soonest first", () => {
  const today = new Date(2026, 11, 10);
  const out = deadlines([g("Late", { deadline: "2027-02-01" }), g("Soon", { deadline: "2026-12-12" }), g("Mid", { deadline: "2026-12-25" })], today);
  expect(out.map((d) => [d.goal.title, d.inDays])).toEqual([["Soon", 2], ["Mid", 15]]);
});
