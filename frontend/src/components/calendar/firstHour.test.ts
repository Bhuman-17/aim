// firstHour.test.ts — The calendar starts at 06:00 unless the user's day or a booked item starts earlier.
import { expect, test } from "vitest";
import { firstHour } from "./firstHour";

const at = (h: number, m = 0) => ({ starts_at: new Date(2026, 11, 8, h, m).toISOString() });

test("06:00 by default, and later preferences or items don't push it later", () => {
  expect(firstHour([])).toBe("06:00:00");
  expect(firstHour([at(9)], "08:00:00")).toBe("06:00:00");
});

test("an earlier working day starts the grid at that hour (rounded down)", () => {
  expect(firstHour([], "05:30:00")).toBe("05:00:00");
  expect(firstHour([], "00:00:00")).toBe("00:00:00");
});

test("an item booked before 06:00 is never hidden above the grid", () => {
  expect(firstHour([at(9), at(0, 15)], "07:00:00")).toBe("00:00:00");
  expect(firstHour([at(4, 45)])).toBe("04:00:00");
});
