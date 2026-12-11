// lazyPages.ts — The code chunks of the pages that load on first visit, in ONE place, so App.tsx
// (React.lazy) and utils/prefetch.ts (hover → load early) use the very same import.
// Calendar pulls in FullCalendar, Insights and the plan page pull in Recharts.
// Called by: App.tsx, utils/prefetch.ts.  Calls: the page modules.  Tested in: utils/prefetch.test.ts.
export const loadCalendar = () => import("./CalendarPage");
export const loadInsights = () => import("./DashboardPage");
export const loadPlan = () => import("./GoalDetailPage");
export const loadOperations = () => import("./OperationsPage");
export const loadTeam = () => import("./TeamPage");

/** Path → its chunk (only lazily loaded pages are listed; the others are in the main bundle). */
export const PAGE_CHUNKS: Record<string, () => Promise<unknown>> = {
  "/calendar": loadCalendar,
  "/insights": loadInsights,
  "/operations": loadOperations,
};
