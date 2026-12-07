// goalText.ts — How a goal's plan shape and status are written and coloured, shared by the goal screens.
// Called by: pages/GoalsPage.tsx, pages/GoalDetailPage.tsx.  Tested in: pages/GoalDetailPage.test.tsx.
import type { Goal } from "../types/api";

export const SHAPE_TEXT: Record<Goal["plan_shape"], string> = {
  effort: "Hours before a deadline",
  countdown: "Countdown to a date",
  routine: "Routine",
  itinerary: "Itinerary",
};

export const STATUS_TEXT: Record<Goal["status"], string> = {
  draft: "Not planned yet",
  planned: "Planned",
  done: "Done",
  archived: "Archived",
};

/** The status chip's colours; the status is always written out too, never colour alone. */
export function statusTone(status: Goal["status"]): string {
  if (status === "planned") return "bg-accent-soft text-accent-ink";
  if (status === "done") return "bg-success-soft text-success-ink";
  return "bg-routine text-muted";
}
