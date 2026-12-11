// DashboardPage.test.tsx — Progress screen with a mocked API: cards, chart tables, goal switch, Ask box,
// and a crashing chart stays inside its ErrorBoundary.
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { ApiError } from "../api/apiClient";
import { progressApi } from "../api/progressApi";
import { dayText, minuteTicks, minutesText } from "../components/progress/format";
import { renderWithProviders } from "../test/renderWithProviders";
import type { GoalProgress } from "../types/api";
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

test("cards, pace with a word, chart tables and step bars", async () => {
  vi.spyOn(progressApi, "get").mockResolvedValue({ goals: [goal("g1", "Crack GATE")], weeks: [] });
  renderWithProviders(<DashboardPage />);

  expect(await screen.findByText("33%")).toBeInTheDocument();
  expect(screen.getByText("Behind")).toBeInTheDocument(); // never colour alone
  const left = screen.getByText("Time left").parentElement as HTMLElement;
  expect(within(left).getByText("6 h 40 min")).toBeInTheDocument();
  expect(screen.getByText("1 missed session was booked again.")).toBeInTheDocument();

  const burndown = screen.getByRole("region", { name: "Work left" });
  expect(within(burndown).getByText(`6 h 40 min left on ${dayText("2026-12-04")}`)).toBeInTheDocument();
  const rows = within(burndown).getAllByRole("row");
  expect(rows).toHaveLength(4); // header + 3 days; the future day shows a dash, not a guess
  expect(within(rows[3]).getByText("–")).toBeInTheDocument();

  const weeks = screen.getByRole("region", { name: "Planned vs done" });
  expect(within(within(weeks).getByRole("list", { name: "Legend" })).getByText("Planned")).toBeInTheDocument();
  expect(within(weeks).getByRole("cell", { name: "3 h 20 min" })).toBeInTheDocument();

  const bars = screen.getAllByRole("progressbar");
  expect(bars.map((b) => b.getAttribute("aria-valuenow"))).toEqual(["100", "16"]);
});

test("switching goals and the empty state", async () => {
  vi.spyOn(progressApi, "get").mockResolvedValue({
    goals: [goal("g1", "Crack GATE"), goal("g2", "Run 5 km", { percent: 70, pace: "on_track" })],
    weeks: [{ week_start: "2026-11-30", planned: 600, actual: 400 }],
  });
  renderWithProviders(<DashboardPage />);
  fireEvent.click(await screen.findByRole("tab", { name: "Run 5 km" }));
  expect(screen.getByText("70%")).toBeInTheDocument();
  expect(screen.getByText("On track")).toBeInTheDocument();
  expect(screen.getByRole("region", { name: "All goals" })).toBeInTheDocument();
});

test("no plans yet points to the chat", async () => {
  vi.spyOn(progressApi, "get").mockResolvedValue({ goals: [], weeks: [] });
  renderWithProviders(<DashboardPage />);
  expect(await screen.findByRole("link", { name: "Plan a goal" })).toHaveAttribute("href", "/plans/new");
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
  await waitFor(() => expect(screen.getByText("This chart couldn't load.")).toBeInTheDocument());
  expect(screen.getByText("33%")).toBeInTheDocument(); // the rest of the page still works
  expect(screen.getByRole("region", { name: "Planned vs done" })).toBeInTheDocument();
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
