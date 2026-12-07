// format.ts — Display helpers for the Progress screen (the numbers themselves come from the backend).
// Called by: components/progress/*.  Tested in: pages/DashboardPage.test.tsx.

/** 200 -> "3 h 20 min", 45 -> "45 min", 120 -> "2 h". */
export function minutesText(minutes: number): string {
  const m = Math.max(0, Math.round(minutes));
  const h = Math.floor(m / 60);
  const rest = m % 60;
  if (h && rest) return `${h} h ${rest} min`;
  return h ? `${h} h` : `${rest} min`;
}

/** Axis tick labels: 30 -> "30 min", 90 -> "1.5 h", 600 -> "10 h". */
export const hoursTick = (minutes: number) =>
  minutes < 60 && minutes > 0 ? `${minutes} min` : `${Number((minutes / 60).toFixed(1))} h`;

const STEPS = [15, 30, 60, 120, 180, 300, 600, 1200, 3000, 6000];

/** Even, readable y-axis ticks (in minutes) from 0 to at least `max`: at most 5 of them. */
export function minuteTicks(max: number): number[] {
  const top = Math.max(1, max);
  const step = STEPS.find((s) => top / s <= 4) ?? Math.ceil(top / 4 / 6000) * 6000;
  const ticks = [];
  for (let t = 0; t < top + step; t += step) ticks.push(t);
  return ticks;
}

/** "2026-12-04" -> "4 Dec" (a calendar date, no time-zone shift). */
export function dayText(isoDay: string): string {
  const [y, m, d] = isoDay.slice(0, 10).split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

/** The chart colours (CSS tokens): "You" = accent, "Plan" = teal. Validated as a pair, light surface. */
export const YOU = "var(--color-accent)";
export const PLAN = "var(--color-plan)";
