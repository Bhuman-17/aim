// LifeGlance.test.tsx — Area cards from the backend minutes, the balance warning text, and "Preview the move"
// showing the proposed change which is then approved.
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { meApi, planChangesApi } from "../../api/pilotApi";
import { progressApi } from "../../api/progressApi";
import { renderWithProviders } from "../../test/renderWithProviders";
import type { Me, PlanChange } from "../../types/api";
import { LifeGlance } from "./LifeGlance";

const change: PlanChange = {
  id: "c9",
  status: "proposed",
  reason: "Life balance: catch up on Fitness",
  items: [
    {
      session_id: "s1", title: "Easy run", action: "move",
      before: { starts_at: "2026-12-09T06:30:00Z", ends_at: "2026-12-09T07:00:00Z" }, kept: null,
      new: [{ starts_at: "2026-12-12T06:30:00Z", ends_at: "2026-12-12T07:00:00Z" }], minutes_done: 0, unplaced_minutes: 0,
    },
  ],
  fits: true,
  leftover_minutes: 0,
};

beforeEach(() => {
  vi.restoreAllMocks();
  vi.spyOn(meApi, "get").mockResolvedValue({ preferences: { area_names: {} } } as unknown as Me);
});

const areas = [
  { area: "office" as const, planned_minutes: 840, done_minutes: 600, due_minutes: 600 },
  { area: "fitness" as const, planned_minutes: 180, done_minutes: 30, due_minutes: 120 },
  { area: "travel" as const, planned_minutes: 0, done_minutes: 0, due_minutes: 0 },
];
const balance = { busy_area: "office" as const, busy_share: 58, slipping_area: "fitness" as const, slipping_done: 30, slipping_due: 120, can_fix: true };

test("shows the busy areas only and the balance warning", async () => {
  renderWithProviders(<LifeGlance areas={areas} balance={balance} />);
  expect(screen.getAllByTestId("area-card")).toHaveLength(2);
  expect(screen.getByText("14h")).toBeInTheDocument();
  expect(screen.getByText("30m done · slipping")).toBeInTheDocument();
  expect(screen.getByRole("note", { name: "Life balance" })).toHaveTextContent("is taking 58% of your time this week");
});

test("Preview the move shows the proposed change; approving applies it", async () => {
  vi.spyOn(progressApi, "balanceFix").mockResolvedValue(change);
  const act = vi.spyOn(planChangesApi, "act").mockResolvedValue({ ...change, status: "applied" });
  renderWithProviders(<LifeGlance areas={areas} balance={balance} />);
  fireEvent.click(screen.getByRole("button", { name: "Preview the move" }));
  fireEvent.click(await screen.findByRole("button", { name: "Move them" }));
  await waitFor(() => expect(act).toHaveBeenCalledWith("c9", "approve"));
});

test("no warning button when there is nothing missed to move; an empty week explains itself", () => {
  renderWithProviders(<LifeGlance areas={[]} balance={{ ...balance, can_fix: false }} />);
  expect(screen.queryByRole("button", { name: "Preview the move" })).not.toBeInTheDocument();
  expect(screen.getByText(/Nothing booked this week yet/)).toBeInTheDocument();
});

test("the Sunday check-in card says the week in words", async () => {
  const { CheckinCard } = await import("./CheckinCard");
  renderWithProviders(
    <CheckinCard
      checkin={{
        week_start: "2026-12-07", week_end: "2026-12-13", planned_minutes: 1080, done_minutes: 840,
        sessions_done: 9, sessions_total: 11, sessions_missed: 2, best_day: "2026-12-08", best_day_minutes: 180,
        areas: [], strongest_area: "office", weakest_area: "fitness",
      }}
    />,
  );
  expect(screen.getByText(/^9 of 11 sessions done, 14 h of 18 h planned\. Best day: Tuesday\. Office went best\. Fitness slipped: 2 missed\.$/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Read the full check-in →" })).toHaveAttribute("href", "/insights");
});
