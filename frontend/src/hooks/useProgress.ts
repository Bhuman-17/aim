// useProgress.ts — Data hooks for the Progress screen (numbers) and its Ask box (Insights agent).
// Called by: pages/DashboardPage.tsx, components/progress/AskProgress.tsx.  Calls: api/progressApi.ts.
// Tested in: pages/DashboardPage.test.tsx.
import { useMutation, useQuery } from "@tanstack/react-query";
import { progressApi } from "../api/progressApi";

export const useProgress = () => useQuery({ queryKey: ["progress"], queryFn: progressApi.get });

export const useAskProgress = () => useMutation({ mutationFn: (question: string) => progressApi.ask(question) });

/** Life balance "Preview the move": a proposed plan change to approve or reject (ReplanCard). */
export const useBalanceFix = () => useMutation({ mutationFn: progressApi.balanceFix });

/** Insights' per-plan fix: "Preview a catch-up" (a proposed change for the ReplanCard). */
export const useCatchUp = () => useMutation({ mutationFn: (goalId: string) => progressApi.catchUp(goalId) });
