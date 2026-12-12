// areas.test.ts — Area names (own name wins, blank falls back) and the hours text.
import { expect, test } from "vitest";
import { AREAS, areaName, hoursText, sentenceCase } from "./areas";

test("six areas, own names win, blank or missing fall back to the default", () => {
  expect(AREAS).toHaveLength(6);
  expect(areaName("office", { area_names: { office: "Day job" } })).toBe("Day job");
  expect(areaName("office", { area_names: { office: "  " } })).toBe("Office");
  expect(areaName(null, null)).toBe("Personal");
});

test("hours text", () => {
  expect(hoursText(45)).toBe("45m");
  expect(hoursText(120)).toBe("2h");
  expect(hoursText(90)).toBe("1h 30m");
});

test("a goal's domain starts with a capital, and abbreviations keep theirs", () => {
  expect(sentenceCase("travel")).toBe("Travel");
  expect(sentenceCase("competitive exam")).toBe("Competitive exam");
  expect(sentenceCase("GATE prep")).toBe("GATE prep");
  expect(sentenceCase(null)).toBe("");
});
