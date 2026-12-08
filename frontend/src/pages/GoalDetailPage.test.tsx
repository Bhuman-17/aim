// GoalDetailPage.test.tsx — The read-only goal page with a mocked API: header, progress, steps, only this
// goal's upcoming sessions, the "no plan yet" and "not found" states, and the link from the Goals list.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { ApiError } from "../api/apiClient";
import { calendarApi, goalsApi } from "../api/pilotApi";
import { progressApi } from "../api/progressApi";
import type { CalendarItem, Goal, GoalProgress } from "../types/api";
import { GoalDetailPage, UPCOMING_MAX } from "./GoalDetailPage";
import { GoalsPage } from "./GoalsPage";

const GOAL: Goal = {
  id: "g1",
  space_id: "s1",
  goal_type: null,
  domain: "exam",
  plan_shape: "effort",
  title: "Crack GATE",
  deadline: "2026-12-20T18:30:00Z",
  priority: "high",
  importance: "critical",
  priority_score: null,
  status: "planned",
  created_at: "2026-12-01T10:00:00Z",
};

const PROGRESS: GoalProgress = {
  goal_id: "g1",
  title: "Crack GATE",
  domain: "exam",
  plan_shape: "effort",
  deadline: GOAL.deadline,
  total_minutes: 600,
  done_minutes: 200,
  left_minutes: 400,
  percent: 33,
  due_minutes: 300,
  pace: "behind",
  sessions_done: 3,
  sessions_missed: 0,
  sessions_left: 5,
  next_session: null,
  burndown: [],
  weeks: [],
  steps: [
    { position: 1, title: "Syllabus", est_minutes: 120, done_minutes: 120, percent: 100 },
    { position: 2, title: "Past papers", est_minutes: 480, done_minutes: 80, percent: 16 },
  ],
};

const inHours = (h: number) => new Date(Date.now() + h * 3_600_000).toISOString();

const session = (id: string, title: string, startH: number, extra: Partial<CalendarItem> = {}): CalendarItem => ({
  item_type: "work_session",
  id,
  title,
  starts_at: inHours(startH),
  ends_at: inHours(startH + 1),
  kind: "flexible",
  status: "planned",
  recurring: false,
  is_pinned: false,
  goal_id: "g1",
  ...extra,
});

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <Routes>
          <Route path="/goals" element={<GoalsPage />} />
          <Route path="/goals/:goalId" element={<GoalDetailPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.restoreAllMocks();
  vi.spyOn(calendarApi, "freeSlots").mockResolvedValue([]);
});

test("shows the goal, its progress, its steps and only its own planned sessions", async () => {
  const get = vi.spyOn(goalsApi, "get").mockResolvedValue(GOAL);
  vi.spyOn(progressApi, "get").mockResolvedValue({ goals: [PROGRESS], weeks: [] });
  vi.spyOn(calendarApi, "items").mockResolvedValue([
    session("a", "Past papers", 2),
    session("b", "Other goal's step", 3, { goal_id: "g2" }),
    session("c", "Done already", 4, { status: "done" }),
    { ...session("d", "Dentist", 5), item_type: "event", goal_id: null },
  ]);
  renderAt("/goals/g1");

  expect(await screen.findByRole("heading", { level: 1, name: "Crack GATE" })).toBeInTheDocument();
  expect(get).toHaveBeenCalledWith("g1");
  expect(screen.getByText("Planned")).toBeInTheDocument();
  expect(await screen.findByText("33%")).toBeInTheDocument();
  expect(screen.getByRole("progressbar", { name: "Syllabus" })).toHaveAttribute("aria-valuenow", "100");

  const upcoming = screen.getByRole("region", { name: "Upcoming sessions" });
  expect(await within(upcoming).findByText("Past papers")).toBeInTheDocument();
  expect(within(upcoming).queryByText("Other goal's step")).not.toBeInTheDocument();
  expect(within(upcoming).queryByText("Done already")).not.toBeInTheDocument();
  expect(within(upcoming).queryByText("Dentist")).not.toBeInTheDocument();
  expect(within(upcoming).getByText(/1 h$/)).toBeInTheDocument();
  // Read-only: no buttons that change anything.
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
});

test(`lists at most ${UPCOMING_MAX} upcoming sessions`, async () => {
  vi.spyOn(goalsApi, "get").mockResolvedValue(GOAL);
  vi.spyOn(progressApi, "get").mockResolvedValue({ goals: [PROGRESS], weeks: [] });
  vi.spyOn(calendarApi, "items").mockResolvedValue(
    Array.from({ length: UPCOMING_MAX + 3 }, (_, i) => session(`s${i}`, `Session ${i}`, 2 + i * 2)),
  );
  renderAt("/goals/g1");
  const upcoming = await screen.findByRole("region", { name: "Upcoming sessions" });
  await within(upcoming).findByText("Session 0");
  expect(within(upcoming).getAllByRole("listitem")).toHaveLength(UPCOMING_MAX);
});

test("a goal without a plan points to the Chat and says no sessions are booked", async () => {
  vi.spyOn(goalsApi, "get").mockResolvedValue({ ...GOAL, status: "draft" });
  vi.spyOn(progressApi, "get").mockResolvedValue({ goals: [], weeks: [] });
  vi.spyOn(calendarApi, "items").mockResolvedValue([]);
  renderAt("/goals/g1");

  expect(await screen.findByText("Not planned yet")).toBeInTheDocument();
  expect(await screen.findByRole("link", { name: "Plan it in the Chat" })).toHaveAttribute("href", "/chat");
  expect(await screen.findByText("No sessions booked in the next 28 days.")).toBeInTheDocument();
});

test("a goal that doesn't exist (or isn't yours) says so, with a way back", async () => {
  vi.spyOn(goalsApi, "get").mockRejectedValue(new ApiError(404, "not_found", "Goal not found"));
  vi.spyOn(progressApi, "get").mockResolvedValue({ goals: [], weeks: [] });
  vi.spyOn(calendarApi, "items").mockResolvedValue([]);
  renderAt("/goals/nope");

  expect(await screen.findByText("This goal doesn't exist or isn't yours.")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /All goals/ })).toHaveAttribute("href", "/goals");
});

test("each goal on the Goals page links to its detail page", async () => {
  vi.spyOn(goalsApi, "list").mockResolvedValue([GOAL]);
  renderAt("/goals");
  const link = await screen.findByRole("link", { name: /Crack GATE/ });
  expect(link).toHaveAttribute("href", "/goals/g1");
});
