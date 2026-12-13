// DeviationChart.test.ts — A trip whose preparation can't finish in time says "At risk" with what to do,
// never a finish date after the trip.
// Called by: vitest.  Calls: ./DeviationChart.tsx.  Tested in: this file.
import { expect, test } from "vitest";
import type { GoalProgress } from "../../types/api";
import { forecastText, statusText } from "./DeviationChart";

test("a trip at risk shows the risk and a fix instead of a date after the trip", () => {
  const trip = { pace: "on_track", at_risk: true, forecast_finish: null, deadline: "2026-12-24T18:30:00Z" } as GoalProgress;
  expect(statusText(trip).text).toBe("At risk");
  expect(forecastText(trip)).toMatch(/before the trip ends.*Free up time/);
});
