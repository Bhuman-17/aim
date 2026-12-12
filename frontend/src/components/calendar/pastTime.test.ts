// pastTime.test.ts — Moves, resizes and new events into the past are refused (pastTime.ts).
import { expect, test } from "vitest";
import { addsInPast, movedIntoPast } from "./pastTime";

const NOW = new Date("2026-12-12T15:00:00+05:30");
const at = (hhmm: string, day = "2026-12-12") => new Date(`${day}T${hhmm}:00+05:30`);

test("a drag to an earlier time today or a past day is refused", () => {
  const original = at("18:00").toISOString();
  expect(movedIntoPast(original, at("10:00"), at("11:00"), NOW)).toBe(true);
  expect(movedIntoPast(original, at("18:00", "2026-12-11"), at("19:00", "2026-12-11"), NOW)).toBe(true);
  expect(movedIntoPast(original, at("16:00"), at("17:00"), NOW)).toBe(false);
});

test("a resize of something under way is fine while it still ends after now", () => {
  const started = at("14:30").toISOString();
  expect(movedIntoPast(started, at("14:30"), at("16:00"), NOW)).toBe(false);
  expect(movedIntoPast(started, at("14:30"), at("14:45"), NOW)).toBe(true); // would end in the past
});

test("adding an event in the past is refused, the current minute is not", () => {
  expect(addsInPast(at("09:00"), NOW)).toBe(true);
  expect(addsInPast(new Date(NOW.getTime() - 30_000), NOW)).toBe(false);
  expect(addsInPast(at("16:00"), NOW)).toBe(false);
});
