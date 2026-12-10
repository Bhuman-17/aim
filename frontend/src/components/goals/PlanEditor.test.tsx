// PlanEditor.test.tsx — Changing a booked plan with a mocked API: only what changed is sent, the preview
// shows what changes, Approve applies it, and an applied change can be undone from "Changes".
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { goalsApi } from "../../api/pilotApi";
import type { Goal, GoalRevision, GoalStep } from "../../types/api";
import { PlanEditor, buildEdit } from "./PlanEditor";

const GOAL: Goal = {
  id: "g1",
  space_id: "s1",
  goal_type: null,
  domain: "travel",
  plan_shape: "effort",
  title: "Dubai trip",
  deadline: "2026-12-25T00:00:00Z",
  priority: "medium",
  importance: "normal",
  priority_score: null,
  status: "planned",
  created_at: "2026-12-01T10:00:00Z",
  budget: { total_inr: 20000, per_person: false, lines: [] },
};

const STEPS: GoalStep[] = [
  { id: "a", position: 1, title: "Book flights", description: null, est_minutes: 60, status: "todo", source_ref: null },
  { id: "b", position: 2, title: "Book hotel", description: null, est_minutes: 120, status: "todo", source_ref: null },
];

const REVISION: GoalRevision = {
  id: "r1",
  goal_id: "g1",
  source: "page",
  status: "proposed",
  summary: ["Steps reordered.", "3 upcoming sessions planned (was 3)."],
  fits: true,
  needed_minutes: 180,
  available_minutes: 900,
  leftover_minutes: 0,
  sessions: [{ step_title: "Book hotel", starts_at: "2026-12-12T04:00:00Z", ends_at: "2026-12-12T05:00:00Z" }],
  created_at: "2026-12-10T10:00:00Z",
  can_undo: false,
};

beforeEach(() => {
  vi.restoreAllMocks();
});

function renderEditor() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <PlanEditor goal={GOAL} steps={STEPS} />
    </QueryClientProvider>,
  );
}

test("buildEdit sends only what changed", () => {
  const draft = STEPS.map((s) => ({ key: s.id, id: s.id, title: s.title, hours: String(s.est_minutes / 60) }));
  const same = { title: GOAL.title, deadline: "2026-12-25", hoursPerDay: "", budget: "20000", draft };
  expect(buildEdit(GOAL, STEPS, same)).toEqual({});
  const changed = buildEdit(GOAL, STEPS, {
    ...same,
    budget: "15000",
    draft: [draft[1], draft[0], { key: "n", title: "Desert safari", hours: "1.5" }],
  });
  expect(changed).toEqual({
    budget_total_inr: 15000,
    steps: [
      { id: "b", title: "Book hotel", est_minutes: 120 },
      { id: "a", title: "Book flights", est_minutes: 60 },
      { title: "Desert safari", est_minutes: 90 },
    ],
  });
});

test("reorder -> preview -> approve, then undo from Changes", async () => {
  vi.spyOn(goalsApi, "revisions").mockResolvedValue([]);
  const propose = vi.spyOn(goalsApi, "proposeEdit").mockResolvedValue(REVISION);
  const act = vi.spyOn(goalsApi, "actOnRevision").mockResolvedValue({ ...REVISION, status: "applied", can_undo: true });
  renderEditor();

  fireEvent.click(screen.getByRole("button", { name: "Edit plan" }));
  expect(screen.getByRole("button", { name: "Preview changes" })).toBeDisabled(); // nothing changed yet
  fireEvent.click(screen.getByRole("button", { name: "Move step 2 up" }));
  fireEvent.click(screen.getByRole("button", { name: "Preview changes" }));

  await waitFor(() =>
    expect(propose).toHaveBeenCalledWith("g1", {
      steps: [
        { id: "b", title: "Book hotel", est_minutes: 120 },
        { id: "a", title: "Book flights", est_minutes: 60 },
      ],
    }),
  );
  expect(await screen.findByText("Steps reordered.")).toBeInTheDocument();

  vi.spyOn(goalsApi, "revisions").mockResolvedValue([{ ...REVISION, status: "applied", can_undo: true }]);
  fireEvent.click(screen.getByRole("button", { name: "Approve change" }));
  await waitFor(() => expect(act).toHaveBeenCalledWith("r1", "approve"));
  expect(await screen.findByText(/Plan updated/)).toBeInTheDocument();

  fireEvent.click(await screen.findByRole("button", { name: "Undo" }));
  await waitFor(() => expect(act).toHaveBeenCalledWith("r1", "undo"));
});

test("a refused edit shows the backend's reason", async () => {
  vi.spyOn(goalsApi, "revisions").mockResolvedValue([]);
  const { ApiError } = await import("../../api/apiClient");
  vi.spyOn(goalsApi, "proposeEdit").mockRejectedValue(
    new ApiError(422, "validation_failed", "'Book flights' has work done on it, so it can't be removed. Rename it instead."),
  );
  renderEditor();
  fireEvent.click(screen.getByRole("button", { name: "Edit plan" }));
  fireEvent.click(screen.getByRole("button", { name: "Remove step 1" }));
  fireEvent.click(screen.getByRole("button", { name: "Preview changes" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("has work done on it");
});
