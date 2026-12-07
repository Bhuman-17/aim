// progressApi.ts — The Progress screen: GET /progress (all numbers) and POST /progress/ask (Insights agent).
// Called by: hooks/useProgress.ts.  Calls: apiClient.ts.  Tested in: pages/DashboardPage.test.tsx (mocked).
import type { Progress } from "../types/api";
import { apiRequest } from "./apiClient";

export const progressApi = {
  get: () => apiRequest<Progress>("/progress"),
  ask: (question: string) =>
    apiRequest<{ answer: string }>("/progress/ask", { method: "POST", body: JSON.stringify({ question }) }),
};
