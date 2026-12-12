// CalendarPage.tsx — The live calendar: week grid (3 days on phones), "Busy now" chips, add / drag /
// resize, tap a session to mark it done / partly done / missed, and the re-plan card with Undo.
// Repeating events: a drag asks "only this one or all of them?"; the item sheet can delete one or all.
// Called by: App.tsx (route /calendar).  Calls: hooks/usePilotData.ts, components/calendar/*.
// Tested in: pages/CalendarPage.test.tsx (busy-now -> re-plan card -> approve -> undo).
import { PageHeader } from "../components/common/PageHeader";
import { useCallback, useMemo, useRef, useState } from "react";
import { AddEventSheet } from "../components/calendar/AddEventSheet";
import { ItemSheet } from "../components/calendar/ItemSheet";
import { ReplanCard } from "../components/calendar/ReplanCard";
import { ScopeSheet } from "../components/calendar/ScopeSheet";
import { WeekCalendar } from "../components/calendar/WeekCalendar";
import { addsInPast, movedIntoPast, PAST_ADD, PAST_MOVE } from "../components/calendar/pastTime";
import { EmptyState } from "../components/common/EmptyState";
import {
  useCalendarRange,
  useCreateEvent,
  useDeleteEvent,
  useGoals,
  useMarkSession,
  useMe,
  useMoveSession,
  usePlanChangeAction,
  useUpdateEvent,
} from "../hooks/usePilotData";
import type { CalendarItem, PlanChange, SessionMark } from "../types/api";
import { addDays, addMinutes, startOfToday } from "../utils/time";

const QUICK_MINUTES = [15, 30, 45, 60];

const nextHalfHour = () => {
  const d = new Date();
  d.setSeconds(0, 0);
  d.setMinutes(d.getMinutes() < 30 ? 30 : 60);
  return d;
};

export function CalendarPage() {
  const [range, setRange] = useState(() => ({ start: startOfToday(), end: addDays(startOfToday(), 7) }));
  const { items, freeSlots } = useCalendarRange(range.start, range.end);
  const me = useMe();
  const goals = useGoals();
  const areaOf = useMemo(() => {
    const byId = new Map((goals.data ?? []).map((g) => [g.id, g.area]));
    return (goalId: string) => byId.get(goalId);
  }, [goals.data]);
  const createEvent = useCreateEvent();
  const updateEvent = useUpdateEvent();
  const deleteEvent = useDeleteEvent();
  const moveSession = useMoveSession();
  const markSession = useMarkSession();
  const changeAction = usePlanChangeAction();

  const [change, setChange] = useState<PlanChange | null>(null);
  const [adding, setAdding] = useState<{ start: Date; end: Date } | null>(null);
  const [open, setOpen] = useState<CalendarItem | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [askScope, setAskScope] = useState<string | null>(null); // title of the repeating event dragged
  const scopeAnswer = useRef<(scope: "this" | "all" | null) => void>(() => {});

  const chooseScope = (title: string) =>
    new Promise<"this" | "all" | null>((resolve) => {
      scopeAnswer.current = resolve;
      setAskScope(title);
    });
  const onScope = useCallback((scope: "this" | "all" | null) => {
    setAskScope(null);
    scopeAnswer.current(scope);
  }, []);

  const onRangeChange = useCallback((start: Date, end: Date) => {
    setRange((r) => (r.start.getTime() === start.getTime() && r.end.getTime() === end.getTime() ? r : { start, end }));
  }, []);

  const showChange = (next: PlanChange | null) => {
    setChange(next);
    setNotice(null);
  };

  const addBusyNow = (minutes: number) => {
    const now = new Date();
    createEvent.mutate(
      { title: `Busy (${minutes} min)`, starts_at: now.toISOString(), ends_at: addMinutes(now, minutes).toISOString() },
      {
        onSuccess: (result) => {
          showChange(result.plan_change);
          if (!result.plan_change) setNotice(`Busy for ${minutes} min added. Nothing in your plan needed to move.`);
        },
        onError: (e) => setNotice(e.message),
      },
    );
  };

  const onMove = async (item: CalendarItem, start: Date, end: Date) => {
    if (movedIntoPast(item.starts_at, start, end)) {
      setNotice(PAST_MOVE);
      return false;
    }
    const times = { starts_at: start.toISOString(), ends_at: end.toISOString() };
    try {
      if (item.item_type === "work_session") {
        await moveSession.mutateAsync({ id: item.id, ...times });
        setNotice(`"${item.title}" moved. AIm will leave it there.`);
      } else if (item.recurring) {
        const scope = await chooseScope(item.title);
        if (!scope) return false;
        const result = await updateEvent.mutateAsync({
          id: item.id,
          changes: { ...times, occurrence_start: item.starts_at, scope },
        });
        showChange(result.plan_change);
      } else {
        const result = await updateEvent.mutateAsync({ id: item.id, changes: times });
        showChange(result.plan_change);
      }
      return true;
    } catch (e) {
      setNotice(e instanceof Error ? e.message : "Couldn't move that.");
      return false;
    }
  };

  const onMark = (mark: SessionMark) => {
    if (!open) return;
    markSession.mutate(
      { id: open.id, mark },
      {
        onSuccess: (result) => {
          setOpen(null);
          showChange(result.plan_change);
          if (!result.plan_change) setNotice(mark.status === "done" ? "Nice work — marked as done." : "Saved.");
        },
      },
    );
  };

  const onDelete = (scope?: "this" | "all") => {
    if (!open) return;
    const which = open.recurring && scope ? { occurrence_start: open.starts_at, scope } : undefined;
    deleteEvent.mutate({ id: open.id, which }, { onSuccess: () => setOpen(null) });
  };

  const act = (action: "approve" | "reject" | "undo") => {
    if (!change) return;
    changeAction.mutate(
      { id: change.id, action },
      {
        onSuccess: (result) => setChange(result),
        onError: (e) => {
          setChange(null);
          setNotice(e.message);
        },
      },
    );
  };

  return (
    <div className="mx-auto flex max-w-[1200px] flex-col gap-4">
      <header className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <PageHeader title="Calendar" hint="Your schedule: plans, events and free time. Tap a free slot to add something." />
        <div className="flex flex-wrap items-center gap-2">
          {/* One compact row on a 360 px phone: "Busy now" label + four short chips. */}
          <div className="flex items-center gap-1.5" role="group" aria-labelledby="busy-now-label">
            <span id="busy-now-label" className="mr-0.5 text-sm font-medium text-muted">
              Busy now
            </span>
            {QUICK_MINUTES.map((m) => {
              const label = m === 60 ? "1h" : `${m}m`;
              return (
                <button
                  key={m}
                  aria-label={`Busy now ${label}`}
                  onClick={() => addBusyNow(m)}
                  disabled={createEvent.isPending}
                  className="min-h-11 min-w-11 rounded-full border border-border bg-surface px-2.5 text-sm font-medium hover:bg-accent-soft disabled:opacity-60 sm:px-4"
                >
                  {label}
                </button>
              );
            })}
          </div>
          <button
            onClick={() => setAdding({ start: nextHalfHour(), end: addMinutes(nextHalfHour(), 60) })}
            className="min-h-11 rounded-full bg-accent px-4 text-sm font-medium text-white"
          >
            Add event
          </button>
        </div>
      </header>

      {notice && (
        <p role="status" className="rounded-xl bg-accent-soft px-3 py-2 text-sm text-accent-ink">
          {notice}
        </p>
      )}
      {(items.error || freeSlots.error) && (
        <p className="rounded-xl bg-care px-3 py-2 text-sm text-care-ink">Couldn't load your calendar. Please refresh.</p>
      )}

      {items.isSuccess && items.data.length === 0 && (
        <EmptyState title="Nothing on these days yet" action={{ to: "/plans/new", label: "Plan a goal" }}>
          Approve a plan in the Chat and its sessions land in your free time here. Tap a free slot to add your own event.
        </EmptyState>
      )}

      <div className="flex flex-col gap-4 lg:flex-row lg:items-start">
        <div className="min-w-0 flex-1">
          <WeekCalendar
            items={items.data ?? []}
            freeSlots={freeSlots.data ?? []}
            dayStart={me.data?.preferences.day_start}
            areaOf={areaOf}
            onRangeChange={onRangeChange}
            onAdd={(start, end) => (addsInPast(start) ? setNotice(PAST_ADD) : setAdding({ start, end }))}
            onOpen={setOpen}
            onMove={onMove}
          />
        </div>
        {change && (
          <div className="order-first lg:order-none lg:sticky lg:top-4 lg:w-80">
            <ReplanCard
              change={change}
              busy={changeAction.isPending}
              onApprove={() => act("approve")}
              onReject={() => act("reject")}
              onUndo={() => act("undo")}
              onClose={() => setChange(null)}
            />
          </div>
        )}
      </div>

      <p className="text-xs text-muted">
        Light green = your free time. Tap empty time to add an event, drag to move, tap a session to mark it done.
      </p>

      {adding && (
        <AddEventSheet
          start={adding.start}
          end={adding.end}
          busy={createEvent.isPending}
          error={createEvent.error?.message}
          onClose={() => {
            setAdding(null);
            createEvent.reset();
          }}
          onSave={(event) =>
            createEvent.mutate(event, {
              onSuccess: (result) => {
                setAdding(null);
                showChange(result.plan_change);
              },
            })
          }
        />
      )}
      {askScope && <ScopeSheet title={askScope} onChoose={onScope} />}
      {open && (
        <ItemSheet
          item={open}
          busy={markSession.isPending || deleteEvent.isPending}
          error={markSession.error?.message ?? deleteEvent.error?.message}
          onMark={onMark}
          onDelete={onDelete}
          onClose={() => {
            setOpen(null);
            markSession.reset();
            deleteEvent.reset();
          }}
        />
      )}
    </div>
  );
}
