// briefing.test.ts — The Home briefing counts and sorts real data correctly; it never invents numbers.
import { expect, test } from "vitest";
import type { CalendarItem, GoalProgress } from "../types/api";
import { attention, dayTimeline, duration, freeLeftToday, greeting, onTrack, stats } from "./briefing";

const now = new Date(2026, 11, 9, 19, 50); // Wed 9 Dec 2026, 19:50 local

const goal = (over: Partial<GoalProgress>): GoalProgress => ({
  goal_id: "g1",
  title: "GATE CSE 2027",
  domain: "exam",
  plan_shape: "effort",
  deadline: new Date(2027, 1, 1).toISOString(),
  total_minutes: 6000,
  done_minutes: 1200,
  left_minutes: 4800,
  percent: 20.6,
  due_minutes: 1800,
  pace: "behind",
  sessions_done: 10,
  sessions_missed: 2,
  sessions_left: 40,
  next_session: null,
  burndown: [],
  weeks: [],
  steps: [],
  ...over,
});

test("area names on the Active goals card start with a capital", () => {
  const card = stats([goal({}), goal({ goal_id: "g2", domain: "hotel booking" })], 0, 0, 0, now)[0];
  expect(card.sub).toBe("Exam, Hotel booking");
});

const at = (h: number, m = 0) => new Date(2026, 11, 9, h, m).toISOString();
const item = (over: Partial<CalendarItem>): CalendarItem => ({
  item_type: "work_session",
  id: "s1",
  title: "OS deadlocks",
  starts_at: at(18),
  ends_at: at(19, 30),
  kind: "flexible",
  status: "planned",
  recurring: false,
  is_pinned: false,
  goal_id: "g1",
  ...over,
});

test("greeting and durations", () => {
  expect(greeting(now)).toBe("Good evening");
  expect(greeting(new Date(2026, 11, 9, 8))).toBe("Good morning");
  expect(duration(90)).toBe("1h 30m");
  expect(duration(45)).toBe("45m");
  expect(duration(120)).toBe("2h");
});

test("free time counts only what is left today", () => {
  const free = freeLeftToday(
    [
      { starts_at: at(19), ends_at: at(20, 30), minutes: 90 }, // 40 min left after 19:50
      { starts_at: at(21), ends_at: at(22), minutes: 60 },
      { starts_at: new Date(2026, 11, 10, 9).toISOString(), ends_at: new Date(2026, 11, 10, 10).toISOString(), minutes: 60 },
    ],
    now,
  );
  expect(free.minutes).toBe(100);
});

test("stats come straight from the numbers", () => {
  const s = stats([goal({}), goal({ goal_id: "g2", pace: "done" })], 600, 492, 100, now);
  expect(s.map((x) => x.value)).toEqual(["1", "82%", "54 days", "1h 40m"]);
  expect(s[1].sub).toBe("8h 12m of 10h done");
});

test("the day timeline marks done, now and next", () => {
  const items = [
    item({ id: "a", starts_at: at(6, 30), ends_at: at(7), status: "done" }),
    item({ id: "b", starts_at: at(19, 45), ends_at: at(20, 15) }),
    item({ id: "c", starts_at: at(21), ends_at: at(22), item_type: "event", goal_id: null, title: "Dinner" }),
    item({ id: "d", starts_at: new Date(2026, 11, 10, 9).toISOString(), ends_at: new Date(2026, 11, 10, 10).toISOString() }),
  ];
  const day = dayTimeline(items, [goal({})], now);
  expect(day.map((d) => d.state)).toEqual(["done", "now", "next"]);
  expect(day[1].sub).toBe("GATE CSE 2027 · 30m");
  expect(day[2].sub).toBe("Event · 1h");
});

test("attention lists behind goals, near deadlines and unread notifications", () => {
  const soon = goal({ goal_id: "g3", title: "Dubai visa", pace: "on_track", deadline: new Date(2026, 11, 11, 23).toISOString() });
  const list = attention(
    [goal({}), soon],
    [{ id: "n1", kind: "autopilot_moved", title: "Autopilot moved Easy run", body: "", plan_change_id: "c", read_at: null, created_at: now.toISOString() }],
    now,
  );
  expect(list.map((a) => a.title)).toEqual(["GATE CSE 2027 is behind", "Dubai visa: due in 3 days", "Autopilot moved Easy run"]);
  expect(list[0].to).toBe("/plans/g1");
});

test("on-track rows round percentages down", () => {
  expect(onTrack([goal({})])[0]).toMatchObject({ percent: 20, status: "Behind" });
});
