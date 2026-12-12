// areas.ts — The six life areas (Office, Learning, Travel, Fitness, Family, Personal): default names and the
// design colours (docs/design/v2 README → Life areas). The user can rename an area (preferences.area_names);
// the colour always stays, and a name is always written next to it (never colour alone).
// Called by: components/common/AreaTag.tsx, pages/GoalsPage.tsx, pages/HomePage.tsx, pages/DashboardPage.tsx,
// pages/SettingsPage.tsx.  Calls: nothing.  Tested in: content/areas.test.ts.
import type { Area, Preferences } from "../types/api";

export const AREAS: Area[] = ["office", "learning", "travel", "fitness", "family", "personal"];

export const DEFAULT_AREA_NAMES: Record<Area, string> = {
  office: "Office",
  learning: "Learning",
  travel: "Travel",
  fitness: "Fitness",
  family: "Family",
  personal: "Personal",
};

/** main = marks and bars, bg = tag background, ink = tag text (≥ 4.5:1 on bg). */
export const AREA_COLOURS: Record<Area, { main: string; bg: string; ink: string }> = {
  office: { main: "#2563EB", bg: "#EFF6FF", ink: "#1E40AF" },
  learning: { main: "#4F46E5", bg: "#EEF2FF", ink: "#3730A3" },
  travel: { main: "#EA580C", bg: "#FFF7ED", ink: "#9A3412" },
  fitness: { main: "#0D9488", bg: "#F0FDFA", ink: "#115E59" },
  family: { main: "#DB2777", bg: "#FDF2F8", ink: "#9D174D" },
  personal: { main: "#64748B", bg: "#F1F5F9", ink: "#334155" },
};

/** The user's name for an area, or the default one. */
export function areaName(area: Area | null | undefined, prefs?: Pick<Preferences, "area_names"> | null): string {
  const key = area ?? "personal";
  const own = prefs?.area_names?.[key]?.trim();
  return own || DEFAULT_AREA_NAMES[key];
}

/** "travel" → "Travel", "competitive exam" → "Competitive exam"; names like "GATE" keep their capitals. */
export function sentenceCase(text: string | null | undefined): string {
  return text ? text.charAt(0).toUpperCase() + text.slice(1) : "";
}

/** Minutes as "6h" / "1h 30m" / "45m" for the area cards. */
export function hoursText(minutes: number): string {
  const h = Math.floor(minutes / 60);
  const m = Math.round(minutes % 60);
  if (h === 0) return `${m}m`;
  return m ? `${h}h ${m}m` : `${h}h`;
}
