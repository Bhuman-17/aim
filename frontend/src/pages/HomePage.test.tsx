// HomePage.test.tsx — The daily briefing from (mocked) real data: stats, today, attention, on track,
// the composer handing the message to the chat, and "Talk to AIm" only when voice is on.
import { fireEvent, screen } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { calendarApi, meApi } from "../api/pilotApi";
import { progressApi } from "../api/progressApi";
import { renderWithProviders } from "../test/renderWithProviders";
import type { GoalProgress, Me } from "../types/api";
import { HomePage } from "./HomePage";

const navigate = vi.fn();
vi.mock("react-router", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-router")>()),
  useNavigate: () => navigate,
}));

const me = (voice: boolean): Me => ({
  id: "u1",
  display_name: "Asha Rao",
  email: null,
  timezone: "Asia/Kolkata",
  terms_accepted_at: "2026-12-01T00:00:00Z",
  spaces: [],
  preferences: {
    day_start: "06:30",
    day_end: "23:00",
    work_weekdays: [0, 1, 2, 3, 4, 5, 6],
    focus_level: "medium",
    max_sessions_per_day: 2,
    approval_mode: "ask",
    autonomy: "copilot",
    reminders_on: true,
    reminder_minutes: 15,
    deadline_days: 3,
    at_risk_alerts: true,
    quiet_start: null,
    quiet_end: null,
    briefing_email: false,
    briefing_hour: 7,
  },
  voice_enabled: voice,
});

const inDays = (n: number) => new Date(Date.now() + n * 86_400_000).toISOString().slice(0, 10);

const goal: GoalProgress = {
  goal_id: "g1",
  title: "Crack GATE",
  domain: "exam prep",
  plan_shape: "effort",
  deadline: inDays(5),
  total_minutes: 600,
  done_minutes: 60,
  left_minutes: 540,
  percent: 10,
  due_minutes: 200,
  pace: "behind",
  sessions_done: 1,
  sessions_missed: 2,
  sessions_left: 6,
  next_session: null,
  burndown: [],
  weeks: [],
  steps: [],
};

beforeEach(() => {
  vi.restoreAllMocks();
  navigate.mockReset();
  vi.spyOn(progressApi, "get").mockResolvedValue({ goals: [goal], weeks: [{ week_start: inDays(-2), planned: 240, actual: 120 }] });
  vi.spyOn(calendarApi, "items").mockResolvedValue([]);
  vi.spyOn(calendarApi, "freeSlots").mockResolvedValue([]);
  vi.spyOn(meApi, "notifications").mockResolvedValue({ unread: 0, items: [] });
});

test("the briefing shows real numbers, what needs attention and whether goals are on track", async () => {
  vi.spyOn(meApi, "get").mockResolvedValue(me(false));
  renderWithProviders(<HomePage />);

  expect(await screen.findByText(/, Asha$/)).toBeInTheDocument();
  expect(await screen.findByText("50%")).toBeInTheDocument(); // 2h of 4h this week
  expect(screen.getByText("Crack GATE is behind")).toBeInTheDocument();
  expect(screen.getByText("Behind · 10%")).toBeInTheDocument();
  expect(screen.getByText("Nothing on the calendar today.")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Talk to AIm" })).not.toBeInTheDocument();
});

test("the composer hands the message to the chat; Talk to AIm shows when voice is on", async () => {
  vi.spyOn(meApi, "get").mockResolvedValue(me(true));
  renderWithProviders(<HomePage />);

  expect(await screen.findByRole("button", { name: "Talk to AIm" })).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Message AIm"), { target: { value: "Run 5 km by March" } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  expect(navigate).toHaveBeenCalledWith(expect.stringMatching(/^\/plans\/new\?new=/), { state: { message: "Run 5 km by March" } });
});

test("while the day loads, a skeleton holds its place (no bare 'Loading…' text)", async () => {
  vi.spyOn(meApi, "get").mockResolvedValue(me(false));
  vi.spyOn(calendarApi, "items").mockReturnValue(new Promise(() => {})); // still loading
  renderWithProviders(<HomePage />);
  expect(await screen.findByRole("status", { name: "Loading…" })).toBeInTheDocument();
  expect(screen.queryByText("Loading your day…")).not.toBeInTheDocument();
});
