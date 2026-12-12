// NotificationsBell.test.tsx — Unread count, opening marks them read, and Undo reverses an Autopilot move.
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { meApi, planChangesApi } from "../../api/pilotApi";
import { renderWithProviders } from "../../test/renderWithProviders";
import type { Notifications, PlanChange } from "../../types/api";
import { NotificationsBell, popupPlace } from "./NotificationsBell";

const data: Notifications = {
  unread: 1,
  items: [
    {
      id: "n1",
      kind: "autopilot_moved",
      title: "Autopilot moved Easy run to Thu 07:00",
      body: "Because: Busy. Tap Undo to put it back.",
      plan_change_id: "c1",
      read_at: null,
      created_at: "2026-12-09T10:00:00Z",
    },
  ],
};

beforeEach(() => vi.restoreAllMocks());

test("shows the unread count, marks read on open, and undoes a move", async () => {
  vi.spyOn(meApi, "notifications").mockResolvedValue(data);
  const read = vi.spyOn(meApi, "markRead").mockResolvedValue({ ...data, unread: 0 });
  const act = vi.spyOn(planChangesApi, "act").mockResolvedValue({} as PlanChange);
  renderWithProviders(<NotificationsBell />);

  const bell = await screen.findByRole("button", { name: "Notifications, 1 new" });
  fireEvent.click(bell);
  expect(screen.getByText("Autopilot moved Easy run to Thu 07:00")).toBeInTheDocument();
  await waitFor(() => expect(read).toHaveBeenCalled());

  fireEvent.click(screen.getByRole("button", { name: "Undo" }));
  await waitFor(() => expect(act).toHaveBeenCalledWith("c1", "undo"));
  expect(await screen.findByText("Undone")).toBeInTheDocument();

  fireEvent.keyDown(window, { key: "Escape" });
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

test("reminders are marked new and open where they point", async () => {
  vi.spyOn(meApi, "notifications").mockResolvedValue({
    unread: 1,
    items: [
      {
        id: "r1",
        kind: "deadline_soon",
        title: "GATE mock tests is due in 3 days",
        body: "Deadline: Sun 13 Dec.",
        plan_change_id: null,
        link: "/plans/g1",
        read_at: null,
        created_at: "2026-12-10T03:30:00Z",
      },
      {
        id: "r0",
        kind: "session_soon",
        title: "In 15 min: Easy run",
        body: "Starts at 07:00.",
        plan_change_id: null,
        link: "/calendar",
        read_at: "2026-12-10T01:00:00Z",
        created_at: "2026-12-10T01:15:00Z",
      },
    ],
  });
  vi.spyOn(meApi, "markRead").mockResolvedValue({ unread: 0, items: [] });
  renderWithProviders(<NotificationsBell />);

  fireEvent.click(await screen.findByRole("button", { name: "Notifications, 1 new" }));
  expect(screen.getByText("New:")).toHaveClass("sr-only");
  expect(screen.getByText("GATE mock tests is due in 3 days").closest("li")).toHaveClass("border-accent");
  expect(screen.getByText("In 15 min: Easy run").closest("li")).not.toHaveClass("border-accent");
  const open = screen.getAllByRole("link", { name: "Open" });
  expect(open.map((a) => a.getAttribute("href"))).toEqual(["/plans/g1", "/calendar"]);
  expect(screen.getByRole("link", { name: "Reminder settings" })).toHaveAttribute("href", "/you");
  fireEvent.click(open[0]);
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

test("the popup stays inside the screen wherever the bell is, and flips up at the bottom", () => {
  const spots: [number, number, number, number][] = [
    [214, 24, 1920, 1080], // the sidebar's bell: it used to open to the left, off the screen
    [214, 24, 1366, 768],
    [338, 6, 390, 844], // the phone's bell, at the right edge
    [200, 760, 1280, 820],
  ];
  for (const [left, top, width, height] of spots) {
    const place = popupPlace({ left, top, bottom: top + 44 }, width, height);
    expect(place.left).toBeGreaterThanOrEqual(12);
    expect(place.left + place.width).toBeLessThanOrEqual(width - 12);
    const free = place.top !== undefined ? height - place.top : height - place.bottom!;
    expect(place.maxHeight).toBeLessThanOrEqual(free - 12);
    expect(place.maxHeight).toBeGreaterThan(240);
  }
  expect(popupPlace({ left: 214, top: 24, bottom: 68 }, 1920, 1080)).toMatchObject({ left: 214, top: 76 });
  expect(popupPlace({ left: 200, top: 760, bottom: 804 }, 1280, 820).bottom).toBe(68);
});

test("a tap outside closes it, a tap inside doesn't", async () => {
  vi.spyOn(meApi, "notifications").mockResolvedValue({ unread: 0, items: [] });
  renderWithProviders(<NotificationsBell />);
  fireEvent.click(await screen.findByRole("button", { name: "Notifications" }));
  fireEvent.pointerDown(screen.getByRole("heading", { name: "Notifications" }));
  expect(screen.getByRole("dialog")).toBeInTheDocument();
  fireEvent.pointerDown(document.body);
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});
