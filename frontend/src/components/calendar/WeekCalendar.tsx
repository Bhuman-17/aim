// WeekCalendar.tsx — The FullCalendar time grid: week view on tablets/laptops, 3 days on phones.
// Shows events (dark), planned work (in its life area's colour), done/missed work, and free time as a light background.
// Drag or resize to move things; tap empty time to add an event; tap an item to open it.
// The grid starts at 06:00, or earlier when the user's day (or anything booked) starts earlier (firstHour.ts).
// Called by: pages/CalendarPage.tsx.  Tested in: by hand at 390 px and 1280 px (FullCalendar needs layout),
// firstHour.test.ts, e2e/main-flow.spec.ts.
import type { DateSelectArg, DatesSetArg, EventClickArg, EventDropArg, EventInput } from "@fullcalendar/core";
import interactionPlugin, { type DateClickArg, type EventResizeDoneArg } from "@fullcalendar/interaction";
import FullCalendar from "@fullcalendar/react";
import timeGridPlugin from "@fullcalendar/timegrid";
import { useMemo } from "react";
import { useMediaQuery } from "../../hooks/useMediaQuery";
import type { Area, CalendarItem, FreeSlot } from "../../types/api";
import { firstHour } from "./firstHour";
import "./weekCalendar.css";

interface Props {
  items: CalendarItem[];
  freeSlots: FreeSlot[];
  /** The user's day start (preferences.day_start, "HH:MM:SS"). */
  dayStart?: string | null;
  onRangeChange: (start: Date, end: Date) => void;
  onAdd: (start: Date, end: Date) => void;
  onOpen: (item: CalendarItem) => void;
  /** A work session's life area (by its goal), for the session colour. */
  areaOf?: (goalId: string) => Area | null | undefined;
  /** Return false (or throw) to put the item back where it was. */
  onMove: (item: CalendarItem, start: Date, end: Date) => Promise<boolean>;
}

function classesFor(item: CalendarItem, area?: Area | null): string[] {
  if (item.item_type === "event") return [item.kind === "fixed" ? "aim-fixed" : "aim-routine"];
  return [
    `aim-session`,
    `aim-${item.status ?? "planned"}`,
    ...(area ? [`aim-area-${area}`] : []),
    ...(item.is_pinned ? ["aim-pinned"] : []),
  ];
}

export function WeekCalendar({ items, freeSlots, dayStart, areaOf, onRangeChange, onAdd, onOpen, onMove }: Props) {
  const wide = useMediaQuery("(min-width: 768px)");

  const events = useMemo<EventInput[]>(
    () => [
      ...freeSlots.map((slot) => ({
        id: `free-${slot.starts_at}`,
        start: slot.starts_at,
        end: slot.ends_at,
        display: "background",
        classNames: ["aim-free"],
      })),
      ...items.map((item) => ({
        id: `${item.item_type}-${item.id}-${item.starts_at}`,
        title: item.title,
        start: item.starts_at,
        end: item.ends_at,
        editable: item.item_type === "event" || item.status === "planned",
        classNames: classesFor(item, item.goal_id ? areaOf?.(item.goal_id) : null),
        extendedProps: { item },
      })),
    ],
    [items, freeSlots, areaOf],
  );

  const moved = async (info: EventDropArg | EventResizeDoneArg) => {
    const item = info.event.extendedProps.item as CalendarItem | undefined;
    const { start, end } = info.event;
    if (!item || !start || !end) return info.revert();
    try {
      if (!(await onMove(item, start, end))) info.revert();
    } catch {
      info.revert();
    }
  };

  return (
    <div className="aim-calendar rounded-2xl border border-border bg-surface p-2 sm:p-3">
      <FullCalendar
        key={wide ? "week" : "three-days"}
        plugins={[timeGridPlugin, interactionPlugin]}
        initialView={wide ? "timeGridWeek" : "timeGridThreeDay"}
        views={{ timeGridThreeDay: { type: "timeGrid", duration: { days: 3 }, buttonText: "3 days" } }}
        headerToolbar={{ left: "prev,next today", center: "title", right: "" }}
        // Text arrows, not FullCalendar's icon font: its icons are role="img" with no text, which screen
        // readers announce as an unnamed image (axe: role-img-alt). The buttons keep their names from
        // FullCalendar's hints ("Previous week", "Next week").
        buttonIcons={false}
        buttonText={{ prev: "‹", next: "›", today: "Today" }}
        firstDay={1}
        nowIndicator
        allDaySlot={false}
        slotMinTime={firstHour(items, dayStart)}
        slotMaxTime="24:00:00"
        scrollTime="08:00:00"
        height="auto"
        expandRows
        slotEventOverlap={false}
        eventTimeFormat={{ hour: "numeric", minute: "2-digit", meridiem: "short" }}
        selectable
        selectMirror
        longPressDelay={300}
        selectLongPressDelay={300}
        editable
        eventResizableFromStart={false}
        events={events}
        datesSet={(arg: DatesSetArg) => onRangeChange(arg.start, arg.end)}
        select={(arg: DateSelectArg) => {
          onAdd(arg.start, arg.end);
          arg.view.calendar.unselect();
        }}
        dateClick={(arg: DateClickArg) => onAdd(arg.date, new Date(arg.date.getTime() + 30 * 60_000))}
        eventClick={(arg: EventClickArg) => {
          const item = arg.event.extendedProps.item as CalendarItem | undefined;
          if (item) onOpen(item);
        }}
        eventDrop={moved}
        eventResize={moved}
      />
    </div>
  );
}
