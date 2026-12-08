// firstHour.ts — Where the calendar grid starts: 06:00, or earlier when the user's day starts earlier or
// something is booked earlier, so nothing ever sits above the visible grid.
// Called by: components/calendar/WeekCalendar.tsx.  Tested in: components/calendar/firstHour.test.ts.
import type { CalendarItem } from "../../types/api";

export const DEFAULT_FIRST_HOUR = 6;

/** "HH:00:00" for FullCalendar's slotMinTime. `dayStart` is the preference ("05:30:00"); item times are
 * shown in the browser's time zone, like the calendar itself. */
export function firstHour(items: Pick<CalendarItem, "starts_at">[], dayStart?: string | null): string {
  let hour = DEFAULT_FIRST_HOUR;
  const fromPreference = dayStart ? Number(dayStart.slice(0, 2)) : NaN;
  if (Number.isInteger(fromPreference)) hour = Math.min(hour, fromPreference);
  for (const item of items) hour = Math.min(hour, new Date(item.starts_at).getHours());
  return `${String(hour).padStart(2, "0")}:00:00`;
}
