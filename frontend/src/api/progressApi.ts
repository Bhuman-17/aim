// progressApi.ts — The Progress screen: GET /progress (all numbers) and POST /progress/ask (Insights agent).
// Called by: hooks/useProgress.ts.  Calls: apiClient.ts.  Tested in: pages/DashboardPage.test.tsx (mocked).
import type { PlanChange, Progress } from "../types/api";
import { apiRequest } from "./apiClient";

export const progressApi = {
  get: () => apiRequest<Progress>("/progress"),
  ask: (question: string) =>
    apiRequest<{ answer: string }>("/progress/ask", { method: "POST", body: JSON.stringify({ question }) }),
  /** "Preview the move": proposes re-spreading the slipping area's missed work (null when nothing to move). */
  /** "Preview a catch-up" for one plan (Insights): its missed work re-booked, or null when nothing can move. */
  catchUp: (goalId: string) => apiRequest<PlanChange | null>(`/progress/goals/${goalId}/catch-up`, { method: "POST" }),
  balanceFix: () => apiRequest<PlanChange | null>("/progress/balance-fix", { method: "POST" }),
};
