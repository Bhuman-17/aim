// pages.ts — Every page's name and its one-line explanation (shown under the title and, for the four
// main sections, under the label in the navigation). One place, so the sidebar, the bottom tabs, the
// page headers and the first-visit tour always say the same thing (docs/design/v2/README.md).
// Called by: components/layout/AppLayout.tsx, components/common/PageHeader.tsx, components/onboarding/Tour.tsx.
// Tested in: components/layout/AppLayout.test.tsx.

export interface PageInfo {
  to: string;
  title: string;
  hint: string; // one short line: what this page is for
}

export const TODAY: PageInfo = { to: "/", title: "Today", hint: "Your day at a glance" };
export const PLANS: PageInfo = { to: "/plans", title: "Plans", hint: "Everything you're working on" };
export const CALENDAR: PageInfo = { to: "/calendar", title: "Calendar", hint: "Your schedule" };
export const INSIGHTS: PageInfo = { to: "/insights", title: "Insights", hint: "Am I on track?" };
export const LIBRARY: PageInfo = { to: "/library", title: "Library", hint: "Your files, notes and photos" };
export const YOU: PageInfo = { to: "/you", title: "You and settings", hint: "What AIm remembers, and how it works for you" };
export const OPERATIONS: PageInfo = { to: "/operations", title: "Operations", hint: "Quality, cost and the review queue" };
export const NEW_PLAN: PageInfo = { to: "/plans/new", title: "New plan", hint: "Tell AIm what you want to do; it asks a little, then plans it" };

/** The four main sections, in order (sidebar and bottom tabs). */
export const MAIN_PAGES: PageInfo[] = [TODAY, PLANS, CALENDAR, INSIGHTS];

/** Start a fresh conversation for a new plan (each plan owns its conversation). */
export function newPlanPath(): string {
  return `${NEW_PLAN.to}?new=${Date.now()}`;
}
