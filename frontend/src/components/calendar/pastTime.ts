// pastTime.ts — Nothing goes into the past: a drag, a resize or a new event that would start (or end)
// before now is put back with a friendly line instead (day run 12 Dec, item 6).
// Called by: pages/CalendarPage.tsx.  Tested in: pastTime.test.ts.

export const PAST_MOVE = "That time has already passed, so I left it where it was. Pick a time from now on.";
export const PAST_ADD = "That time has already passed. Tap a time from now on to add something.";

/** A move or resize that would put the item in the past. A resize of something already under way
 * (its start unchanged) is fine as long as it still ends after now. */
export function movedIntoPast(originalStart: string, start: Date, end: Date, now: Date = new Date()): boolean {
  if (end.getTime() <= now.getTime()) return true;
  const moved = start.getTime() !== new Date(originalStart).getTime();
  return moved && start.getTime() < now.getTime();
}

/** A new event starting more than a minute ago (a tap on the current slot is still fine). */
export function addsInPast(start: Date, now: Date = new Date()): boolean {
  return start.getTime() < now.getTime() - 60_000;
}
