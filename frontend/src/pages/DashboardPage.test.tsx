// DashboardPage.test.tsx — Insights with a mocked API: one line, KPIs, deviation chart + catch-up, balance, Ask box,
// and a crashing chart stays inside its ErrorBoundary.
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { ApiError } from "../api/apiClient";
import { meApi } from "../api/pilotApi";
import { progressApi } from "../api/progressApi";
import { dayText, minuteTicks, minutesText } from "../components/progress/format";
import { renderWithProviders } from "../test/renderWithProviders";
import type { GoalProgress, Me } from "../types/api";
import { DashboardPage } from "./DashboardPage";

const goal = (id: string, title: string, extra: Partial<GoalProgress> = {}): GoalProgress => ({
  goal_id: id,
  title,
  domain: "exam",
  plan_shape: "effort",
  deadline: "2026-12-20T18:30:00Z",
  total_minutes: 600,
  done_minutes: 200,
  left_minutes: 400,
  percent: 33,
  due_minutes: 300,
  pace: "behind",
  sessions_done: 3,
  sessions_missed: 1,
  sessions_left: 5,
  next_session: "2026-12-05T04:30:00Z",
  burndown: [
    { day: "2026-12-01", ideal: 600, actual: 600 },
    { day: "2026-12-04", ideal: 450, actual: 400 },
    { day: "2026-12-20", ideal: 0, actual: null },
  ],
  weeks: [{ week_start: "2026-11-30", planned: 300, actual: 200 }],
  steps: [
    { position: 1, title: "Syllabus", est_minutes: 120, done_minutes: 120, percent: 100 },
    { position: 2, title: "Past papers", est_minutes: 480, done_minutes: 80, percent: 16 },
  ],
  ...extra,
});

beforeEach(() => vi.restoreAllMocks());

test("one line, KPI cards, deviation chart with status and forecast, balance, heatmap and deadlines", async () => {
  vi.spyOn(meApi, "get").mockResolvedValue({ preferences: { area_names: {} } } as unknown as Me);
  vi.spyOn(progressApi, "get").mockResolvedValue({
    goals: [
      goal("g1", "Crack GATE", { area: "learning", points_behind: 11, forecast_finish: "2026-12-28", can_catch_up: true }),
      goal("g2", "Run 5 km", { percent: 70, pace: "on_track", area: "fitness", points_behind: -3 }),
    ],
    weeks: [
      { week_start: "2026-11-23", planned: 600, actual: 300 },
      { week_start: "2026-11-30", planned: 600, actual: 420 },
    ],
    areas: [{ area: "learning", planned_minutes: 600, done_minutes: 420, due_minutes: 480 }],
    balance: null,
    days: [{ day: "2026-12-03", minutes: 45 }, { day: "2026-12-04", minutes: 90 }],
    streak: 2,
    best_streak: 5,
    week_sessions_done: 3,
    week_sessions_due: 4,
  });
  renderWithProviders(<DashboardPage />);

  expect(await screen.findByText("Crack GATE is 11 points behind; Run 5 km is ahead.")).toBeInTheDocument();
  const kpi = screen.getAllByTestId("kpi");
  expect(within(kpi[0]).getByText("3 / 4")).toBeInTheDocument();
  expect(within(kpi[1]).getByText("+2 h vs last week")).toBeInTheDocument();
  expect(within(kpi[2]).getByText("1 of 2")).toBeInTheDocument();
  expect(within(kpi[3]).getByText("Best: 5 days")).toBeInTheDocument();

  const chart = screen.getByRole("region", { name: "Plan vs actual" });
  expect(within(chart).getByText("Slightly behind · 11 points · 1 missed")).toBeInTheDocument(); // words, not colour alone
  expect(within(chart).getByText(`At this pace you finish on ${dayText("2026-12-28")}, 7 days after the deadline.`)).toBeInTheDocument();
  expect(within(chart).getByRole("button", { name: "Preview a catch-up" })).toBeInTheDocument();
  fireEvent.click(within(chart).getByRole("button", { name: "Run 5 km" }));
  expect(within(chart).getByText("On track · ahead by 3 points")).toBeInTheDocument();
  expect(within(chart).getByRole("link", { name: "Open the plan" })).toHaveAttribute("href", "/plans/g2");

  expect(screen.getByText("7h / 10h")).toBeInTheDocument(); // life balance, learning
  expect(screen.getByRole("img", { name: /Work done on 2 of the last 2 days; current streak 2 days/ })).toBeInTheDocument();
  expect(screen.getByRole("region", { name: "Coming up · next 30 days" })).toBeInTheDocument();
});

test("Preview a catch-up shows the proposed change for that plan", async () => {
  vi.spyOn(progressApi, "get").mockResolvedValue({ goals: [goal("g1", "Crack GATE", { can_catch_up: true })], weeks: [] });
  const catchUp = vi.spyOn(progressApi, "catchUp").mockResolvedValue({
    id: "c1", status: "proposed", reason: "Catch up on Crack GATE", fits: true, leftover_minutes: 0,
    items: [{ session_id: "s1", title: "Past papers", action: "move", before: { starts_at: "2026-12-03T04:30:00Z", ends_at: "2026-12-03T05:30:00Z" },
      kept: null, new: [{ starts_at: "2026-12-06T04:30:00Z", ends_at: "2026-12-06T05:30:00Z" }], minutes_done: 0, unplaced_minutes: 0 }],
  });
  renderWithProviders(<DashboardPage />);
  fireEvent.click(await screen.findByRole("button", { name: "Preview a catch-up" }));
  expect(await screen.findByRole("button", { name: "Move them" })).toBeInTheDocument();
  expect(catchUp).toHaveBeenCalledWith("g1");
});

test("no plans yet points to the chat", async () => {
  vi.spyOn(progressApi, "get").mockResolvedValue({ goals: [], weeks: [] });
  renderWithProviders(<DashboardPage />);
  expect((await screen.findByRole("link", { name: "Plan a goal" })).getAttribute("href")).toMatch(/^\/plans\/new/);
});

test("the Ask box shows the Insights answer", async () => {
  vi.spyOn(progressApi, "get").mockResolvedValue({ goals: [], weeks: [] });
  const ask = vi.spyOn(progressApi, "ask").mockResolvedValue({ answer: "Last week you did 3 h 20 min of 5 h." });
  renderWithProviders(<DashboardPage />);
  fireEvent.click(screen.getByRole("button", { name: "How much did I study last week?" }));
  expect(await screen.findByText("Last week you did 3 h 20 min of 5 h.")).toBeInTheDocument();
  expect(ask).toHaveBeenCalledWith("How much did I study last week?");
});

test("a used-up daily AI limit is a calm notice, not an error", async () => {
  vi.spyOn(progressApi, "get").mockResolvedValue({ goals: [], weeks: [] });
  vi.spyOn(progressApi, "ask").mockRejectedValue(
    new ApiError(429, "limit_reached", "You've used today's AI requests (150). They reset at midnight."),
  );
  renderWithProviders(<DashboardPage />);
  fireEvent.click(screen.getByRole("button", { name: "How much did I study last week?" }));
  expect(await screen.findByText(/You've used today's AI requests/)).toHaveAttribute("role", "status");
  expect(screen.queryByRole("alert")).toBeNull();
});

test("a broken chart stays inside its own box", async () => {
  vi.spyOn(console, "error").mockImplementation(() => {});
  const broken = goal("g1", "Crack GATE", { burndown: null as unknown as GoalProgress["burndown"] });
  vi.spyOn(progressApi, "get").mockResolvedValue({ goals: [broken], weeks: [] });
  renderWithProviders(<DashboardPage />);
  await waitFor(() => expect(screen.getByText("This part couldn't load.")).toBeInTheDocument());
  expect(screen.getByRole("region", { name: "Am I on track?" })).toBeInTheDocument(); // the rest of the page still works
});

test("minutes text", () => {
  expect([0, 45, 60, 200].map(minutesText)).toEqual(["0 min", "45 min", "1 h", "3 h 20 min"]);
});

test("y-axis ticks are even and cover the largest value", () => {
  expect(minuteTicks(42)).toEqual([0, 15, 30, 45]);
  expect(minuteTicks(1170)).toEqual([0, 300, 600, 900, 1200]);
  expect(minuteTicks(0)).toEqual([0, 15]);
  for (const max of [1, 59, 61, 500, 4000, 25000]) {
    const t = minuteTicks(max);
    expect(t.length).toBeLessThanOrEqual(6);
    expect(t[t.length - 1]).toBeGreaterThanOrEqual(max);
  }
});
