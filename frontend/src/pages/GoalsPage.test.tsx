// GoalsPage.test.tsx — Plans: cards with area tag (own area name), pace and next step; area filter chips.
import { fireEvent, screen, within } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { chatApi } from "../api/chatApi";
import { goalsApi, meApi } from "../api/pilotApi";
import { progressApi } from "../api/progressApi";
import { renderWithProviders } from "../test/renderWithProviders";
import type { Goal, GoalProgress, Me } from "../types/api";
import { GoalsPage } from "./GoalsPage";

const at = "2026-12-20T23:59:00+05:30";
const goal = (id: string, title: string, area: Goal["area"]): Goal => ({
  id, space_id: "s1", goal_type: null, domain: null, plan_shape: "effort", title, deadline: at,
  priority: "medium", importance: "normal", priority_score: null, status: "planned", created_at: at, area,
});
const progress = (goal_id: string, pace: GoalProgress["pace"]): GoalProgress => ({
  goal_id, title: "", domain: null, plan_shape: "effort", deadline: at, total_minutes: 600, done_minutes: 300,
  left_minutes: 300, percent: 50, due_minutes: 300, pace, sessions_done: 3, sessions_missed: 0, sessions_left: 4,
  next_session: "2026-12-12T18:00:00+05:30", burndown: [], weeks: [], steps: [],
});

beforeEach(() => {
  vi.restoreAllMocks();
  vi.spyOn(goalsApi, "list").mockResolvedValue([goal("g1", "Crack GATE", "learning"), goal("g2", "Run a 5K", "fitness")]);
  vi.spyOn(progressApi, "get").mockResolvedValue({ goals: [progress("g1", "on_track"), progress("g2", "behind")], weeks: [] });
  vi.spyOn(chatApi, "list").mockResolvedValue([]);
  vi.spyOn(meApi, "get").mockResolvedValue({ preferences: { area_names: { fitness: "Health" } } } as unknown as Me);
});

test("cards show the area, pace, progress and next session; chips filter by area", async () => {
  renderWithProviders(<GoalsPage />);
  const cards = await screen.findAllByTestId("plan-card");
  expect(cards).toHaveLength(2);
  expect(await within(cards[1]).findByText("Health")).toBeInTheDocument(); // the user's own area name
  expect(await within(cards[1]).findByText("Slightly behind")).toBeInTheDocument();
  expect(within(cards[0]).getByText("50% done")).toBeInTheDocument();
  expect(within(cards[0]).getByText(/^Next:/)).toBeInTheDocument();

  const fitness = screen.getByRole("button", { name: /Health · 1/ });
  fireEvent.click(fitness);
  expect(fitness).toHaveAttribute("aria-pressed", "true");
  expect(screen.getAllByTestId("plan-card")).toHaveLength(1);
  expect(screen.getByText("Run a 5K")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: /All · 2/ }));
  expect(screen.getAllByTestId("plan-card")).toHaveLength(2);
});
