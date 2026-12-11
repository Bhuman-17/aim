// GoalDetailPage.test.tsx — The read-only goal page with a mocked API: header, progress, steps, only this
// goal's upcoming sessions, the "no plan yet" and "not found" states, and the link from the Goals list.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router";
import { ApiError } from "../api/apiClient";
import { calendarApi, goalsApi, meApi } from "../api/pilotApi";
import { progressApi } from "../api/progressApi";
import type { CalendarItem, Goal, GoalProgress, Me } from "../types/api";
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
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/plans" element={<GoalsPage />} />
          <Route path="/plans/:goalId" element={<GoalDetailPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const ME: Me = {
  id: "u1",
  display_name: "Asha",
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
};

beforeEach(() => {
  vi.restoreAllMocks();
  vi.spyOn(calendarApi, "freeSlots").mockResolvedValue([]);
  vi.spyOn(meApi, "get").mockResolvedValue(ME);
  vi.spyOn(goalsApi, "steps").mockResolvedValue([
    {
      id: "st1",
      position: 1,
      title: "Read the syllabus",
      description: "Know what's in.",
      est_minutes: 90,
      status: "done",
      source_ref: { kind: "url", url: "https://gate.example.org/syllabus", title: "Official syllabus" },
    },
    { id: "st2", position: 2, title: "Past papers", description: null, est_minutes: 600, status: "todo", source_ref: null },
  ]);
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
  renderAt("/plans/g1");

  expect(await screen.findByRole("heading", { level: 1, name: "Crack GATE" })).toBeInTheDocument();
  expect(get).toHaveBeenCalledWith("g1");
  expect(screen.getByText("Planned")).toBeInTheDocument();
  expect(await screen.findByRole("img", { name: "33% done" })).toBeInTheDocument(); // the completion ring
  expect(screen.getByRole("progressbar", { name: "Syllabus" })).toHaveAttribute("aria-valuenow", "100");

  const upcoming = screen.getByRole("region", { name: "Upcoming sessions" });
  expect(await within(upcoming).findByText("Past papers")).toBeInTheDocument();
  expect(within(upcoming).queryByText("Other goal's step")).not.toBeInTheDocument();
  expect(within(upcoming).queryByText("Done already")).not.toBeInTheDocument();
  expect(within(upcoming).queryByText("Dentist")).not.toBeInTheDocument();
  expect(within(upcoming).getByText(/1 h$/)).toBeInTheDocument();

  // The steps with their sources.
  const plan = screen.getByRole("region", { name: "The plan, step by step" });
  expect(await within(plan).findByRole("link", { name: /Source: Official syllabus/ })).toHaveAttribute(
    "href",
    "https://gate.example.org/syllabus",
  );
  expect(within(plan).getByText("No source")).toBeInTheDocument();
  expect(screen.queryByRole("region", { name: "Book and do" })).not.toBeInTheDocument(); // none saved
});

test("the links and budget saved with the goal are shown again after approval", async () => {
  vi.spyOn(goalsApi, "get").mockResolvedValue({
    ...GOAL,
    links: [{ kind: "train", label: "Official: IRCTC trains", url: "https://www.irctc.co.in/", source: "template" }],
    budget: {
      total_inr: 20000,
      per_person: false,
      lines: [
        { label: "Travel", percent: 60, amount_inr: 12000 },
        { label: "Stay", percent: 40, amount_inr: 8000 },
      ],
    },
  });
  vi.spyOn(progressApi, "get").mockResolvedValue({ goals: [PROGRESS], weeks: [] });
  vi.spyOn(calendarApi, "items").mockResolvedValue([]);
  renderAt("/plans/g1");

  const book = await screen.findByRole("region", { name: "Book and do" });
  const link = within(book).getByRole("link", { name: /Official: IRCTC trains/ });
  expect(link).toHaveAttribute("href", "https://www.irctc.co.in/");
  expect(link).toHaveAttribute("rel", "noreferrer noopener");
  const budget = screen.getByRole("region", { name: "Budget" });
  expect(within(budget).getByRole("heading", { level: 2 })).toHaveTextContent("Budget · ₹20,000");
  expect(within(budget).getByText("₹12,000")).toBeInTheDocument();
});

test("the .ics download asks for the chosen reminder; autonomy is saved from the goal page", async () => {
  vi.spyOn(goalsApi, "get").mockResolvedValue(GOAL);
  vi.spyOn(progressApi, "get").mockResolvedValue({ goals: [PROGRESS], weeks: [] });
  vi.spyOn(calendarApi, "items").mockResolvedValue([]);
  const exportIcs = vi.spyOn(goalsApi, "exportIcs").mockResolvedValue(new Blob(["BEGIN:VCALENDAR"]));
  const update = vi.spyOn(meApi, "updatePreferences").mockResolvedValue({ ...ME.preferences, autonomy: "autopilot" });
  URL.createObjectURL = vi.fn(() => "blob:x");
  URL.revokeObjectURL = vi.fn();
  const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  renderAt("/plans/g1");

  fireEvent.change(await screen.findByLabelText("Remind me"), { target: { value: "30" } });
  fireEvent.click(screen.getByRole("button", { name: "Download .ics" }));
  await waitFor(() => expect(click).toHaveBeenCalled());
  expect(exportIcs).toHaveBeenCalledWith("g1", 30);

  fireEvent.click(await screen.findByRole("radio", { name: /Autopilot/ }));
  await waitFor(() => expect(update).toHaveBeenCalledWith({ autonomy: "autopilot" }));
  // PDF = the browser print window with print styles (no WeasyPrint needed).
  expect(screen.getByRole("button", { name: "Download PDF" })).toBeInTheDocument(); // print styles, no WeasyPrint
});

test(`lists at most ${UPCOMING_MAX} upcoming sessions`, async () => {
  vi.spyOn(goalsApi, "get").mockResolvedValue(GOAL);
  vi.spyOn(progressApi, "get").mockResolvedValue({ goals: [PROGRESS], weeks: [] });
  vi.spyOn(calendarApi, "items").mockResolvedValue(
    Array.from({ length: UPCOMING_MAX + 3 }, (_, i) => session(`s${i}`, `Session ${i}`, 2 + i * 2)),
  );
  renderAt("/plans/g1");
  const upcoming = await screen.findByRole("region", { name: "Upcoming sessions" });
  await within(upcoming).findByText("Session 0");
  expect(within(upcoming).getAllByRole("listitem")).toHaveLength(UPCOMING_MAX);
});

test("a goal without a plan points to the Chat and says no sessions are booked", async () => {
  vi.spyOn(goalsApi, "get").mockResolvedValue({ ...GOAL, status: "draft" });
  vi.spyOn(progressApi, "get").mockResolvedValue({ goals: [], weeks: [] });
  vi.spyOn(calendarApi, "items").mockResolvedValue([]);
  renderAt("/plans/g1");

  expect(await screen.findByText("Not planned yet")).toBeInTheDocument();
  expect(await screen.findByRole("link", { name: "Plan it in the Chat" })).toHaveAttribute("href", "/plans/new");
  expect(await screen.findByText("No sessions booked in the next 28 days.")).toBeInTheDocument();
});

test("a goal that doesn't exist (or isn't yours) says so, with a way back", async () => {
  vi.spyOn(goalsApi, "get").mockRejectedValue(new ApiError(404, "not_found", "Goal not found"));
  vi.spyOn(progressApi, "get").mockResolvedValue({ goals: [], weeks: [] });
  vi.spyOn(calendarApi, "items").mockResolvedValue([]);
  renderAt("/plans/nope");

  expect(await screen.findByText("This goal doesn't exist or isn't yours.")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /All goals/ })).toHaveAttribute("href", "/plans");
});

test("each goal on the Goals page links to its detail page", async () => {
  vi.spyOn(goalsApi, "list").mockResolvedValue([GOAL]);
  renderAt("/plans");
  const link = await screen.findByRole("link", { name: /Crack GATE/ });
  expect(link).toHaveAttribute("href", "/plans/g1");
});

test("Download PDF opens the print window; the print copy carries the AI-generated line", async () => {
  vi.spyOn(goalsApi, "get").mockResolvedValue(GOAL);
  vi.spyOn(progressApi, "get").mockResolvedValue({ goals: [PROGRESS], weeks: [] });
  vi.spyOn(calendarApi, "items").mockResolvedValue([]);
  const print = vi.spyOn(window, "print").mockImplementation(() => {});
  renderAt("/plans/g1");

  fireEvent.click(await screen.findByRole("button", { name: "Download PDF" }));
  expect(print).toHaveBeenCalledOnce();
  expect(screen.getByText(/AI-generated plan · may contain mistakes/)).toHaveClass("aim-print-only");
  expect(screen.getByRole("link", { name: /All goals/ })).toHaveClass("aim-no-print");
});

test("the plan's life area can be changed from its page", async () => {
  vi.spyOn(goalsApi, "get").mockResolvedValue({ ...GOAL, area: "learning" });
  vi.spyOn(progressApi, "get").mockResolvedValue({ goals: [PROGRESS], weeks: [] });
  vi.spyOn(calendarApi, "items").mockResolvedValue([]);
  const setArea = vi.spyOn(goalsApi, "setArea").mockResolvedValue({ ...GOAL, area: "office" });
  renderAt("/plans/g1");
  const select = await screen.findByRole("combobox", { name: "Area" });
  expect(select).toHaveValue("learning");
  fireEvent.change(select, { target: { value: "office" } });
  await waitFor(() => expect(setArea).toHaveBeenCalledWith("g1", "office"));
});
