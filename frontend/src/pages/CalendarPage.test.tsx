// CalendarPage.test.tsx — Busy now -> re-plan card -> "Move them" -> Undo, and marking a session missed.
// FullCalendar needs real layout, so WeekCalendar is replaced by a simple list here.
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { calendarApi, eventsApi, planChangesApi, sessionsApi } from "../api/pilotApi";
import { renderWithProviders } from "../test/renderWithProviders";
import type { CalendarItem, PlanChange } from "../types/api";
import { CalendarPage } from "./CalendarPage";

vi.mock("../components/calendar/WeekCalendar", () => ({
  WeekCalendar: ({ items, onOpen }: { items: CalendarItem[]; onOpen: (i: CalendarItem) => void }) => (
    <ul>
      {items.map((i) => (
        <li key={i.id}>
          <button onClick={() => onOpen(i)}>{i.title}</button>
        </li>
      ))}
    </ul>
  ),
}));

const SESSION: CalendarItem = {
  item_type: "work_session",
  id: "s1",
  title: "Read chapter 1",
  starts_at: "2026-12-04T12:30:00Z",
  ends_at: "2026-12-04T13:30:00Z",
  kind: "flexible",
  status: "planned",
  recurring: false,
  is_pinned: false,
};

const CHANGE: PlanChange = {
  id: "c1",
  status: "proposed",
  reason: "“Busy (30 min)” clashed with your plan",
  items: [
    {
      session_id: "s1",
      title: "Read chapter 1",
      action: "move",
      before: { starts_at: SESSION.starts_at, ends_at: SESSION.ends_at },
      kept: null,
      new: [{ starts_at: "2026-12-05T12:30:00Z", ends_at: "2026-12-05T13:30:00Z" }],
      minutes_done: 0,
      unplaced_minutes: 0,
    },
  ],
  fits: true,
  leftover_minutes: 0,
};

beforeEach(() => {
  vi.restoreAllMocks();
  vi.spyOn(calendarApi, "items").mockResolvedValue([SESSION]);
  vi.spyOn(calendarApi, "freeSlots").mockResolvedValue([]);
});

test("busy now shows the re-plan card; Move them applies it and Undo puts it back", async () => {
  const create = vi.spyOn(eventsApi, "create").mockResolvedValue({
    event: {} as never,
    clashes: [],
    plan_change: CHANGE,
  });
  const act = vi
    .spyOn(planChangesApi, "act")
    .mockResolvedValueOnce({ ...CHANGE, status: "applied" })
    .mockResolvedValueOnce({ ...CHANGE, status: "undone" });

  renderWithProviders(<CalendarPage />);
  fireEvent.click(screen.getByRole("button", { name: "Busy now 30m" }));

  expect(await screen.findByText("1 session to move")).toBeInTheDocument();
  expect(screen.getByText("Order kept · still on track.")).toBeInTheDocument();
  expect(create.mock.calls[0][0].title).toBe("Busy (30 min)");

  fireEvent.click(screen.getByRole("button", { name: "Move them" }));
  expect(await screen.findByText("Moved 1 session")).toBeInTheDocument();
  expect(act).toHaveBeenCalledWith("c1", "approve");

  fireEvent.click(screen.getByRole("button", { name: "Undo" }));
  expect(await screen.findByText("Put back as it was")).toBeInTheDocument();
  expect(act).toHaveBeenLastCalledWith("c1", "undo");
});

test("marking a session missed asks for a re-plan of the missed work", async () => {
  const mark = vi.spyOn(sessionsApi, "mark").mockResolvedValue({
    session: { ...SESSION, step_id: "st1", status: "missed", actual_minutes: 0, is_pinned: false },
    plan_change: { ...CHANGE, reason: "“Read chapter 1” was missed", items: [{ ...CHANGE.items[0], action: "rebook" }] },
  });

  renderWithProviders(<CalendarPage />);
  fireEvent.click(await screen.findByRole("button", { name: "Read chapter 1" }));
  fireEvent.click(screen.getByRole("button", { name: "Missed" }));

  await waitFor(() => expect(mark).toHaveBeenCalledWith("s1", { status: "missed" }));
  expect(await screen.findByText("“Read chapter 1” was missed")).toBeInTheDocument();
});

test("a partly done session needs the minutes done", async () => {
  const mark = vi.spyOn(sessionsApi, "mark").mockResolvedValue({
    session: { ...SESSION, step_id: "st1", status: "partial", actual_minutes: 20, is_pinned: false },
    plan_change: null,
  });

  renderWithProviders(<CalendarPage />);
  fireEvent.click(await screen.findByRole("button", { name: "Read chapter 1" }));
  fireEvent.click(screen.getByRole("button", { name: "Partly" }));
  fireEvent.change(screen.getByLabelText("How many of the 60 minutes did you do?"), { target: { value: "20" } });
  fireEvent.click(screen.getByRole("button", { name: "Save and re-plan the rest" }));

  await waitFor(() => expect(mark).toHaveBeenCalledWith("s1", { status: "partial", actual_minutes: 20 }));
});
