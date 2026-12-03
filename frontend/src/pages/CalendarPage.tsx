// CalendarPage.tsx — Day 1: this week's events and sessions, free time, and quick events.
// Day 3 replaces the list with FullCalendar (drag, resize, tap a free slot) and adds re-planning.
import { useMemo, useState, type FormEvent } from "react";
import { useCalendarRange, useCreateEvent } from "../hooks/usePilotData";
import type { Clash } from "../types/api";
import { addDays, addMinutes, formatDay, formatTime, localInputToIso, startOfToday } from "../utils/time";

const QUICK_MINUTES = [15, 30, 45, 60];

export function CalendarPage() {
  const start = useMemo(() => startOfToday(), []);
  const end = useMemo(() => addDays(start, 7), [start]);
  const { items, freeSlots } = useCalendarRange(start, end);
  const createEvent = useCreateEvent();
  const [clashes, setClashes] = useState<Clash[]>([]);
  const [title, setTitle] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");

  const addBusyNow = (minutes: number) => {
    const now = new Date();
    createEvent.mutate(
      { title: "Busy", starts_at: now.toISOString(), ends_at: addMinutes(now, minutes).toISOString() },
      { onSuccess: (result) => setClashes(result.clashes) },
    );
  };

  const addEvent = (e: FormEvent) => {
    e.preventDefault();
    createEvent.mutate(
      { title, starts_at: localInputToIso(from), ends_at: localInputToIso(to) },
      {
        onSuccess: (result) => {
          setClashes(result.clashes);
          setTitle("");
        },
      },
    );
  };

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">This week</h1>
        <div className="flex gap-2">
          {QUICK_MINUTES.map((m) => (
            <button key={m} onClick={() => addBusyNow(m)} className="rounded-lg border border-slate-300 bg-white px-3 py-1 text-sm">
              Busy now {m}m
            </button>
          ))}
        </div>
      </header>

      {createEvent.error && <p className="text-sm text-red-600">{createEvent.error.message}</p>}
      {clashes.length > 0 && (
        <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
          That clashes with {clashes.length} planned session{clashes.length > 1 ? "s" : ""}. Re-planning arrives on Day 3.
        </p>
      )}

      <form onSubmit={addEvent} className="grid gap-2 rounded-xl bg-white p-4 shadow-sm sm:grid-cols-4">
        <input required value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Meet a friend" className="rounded border p-2 sm:col-span-4" />
        <input required type="datetime-local" value={from} onChange={(e) => setFrom(e.target.value)} className="rounded border p-2 sm:col-span-2" />
        <input required type="datetime-local" value={to} onChange={(e) => setTo(e.target.value)} className="rounded border p-2 sm:col-span-2" />
        <button className="rounded-lg bg-slate-900 px-4 py-2 text-white sm:col-span-4" disabled={createEvent.isPending}>
          Add event
        </button>
      </form>

      <section>
        <h2 className="mb-2 font-medium">On your calendar</h2>
        {items.isLoading && <p className="text-slate-500">Loading…</p>}
        {items.data?.length === 0 && <p className="text-slate-500">Nothing yet. Add an event or plan a goal.</p>}
        <ul className="flex flex-col gap-2">
          {items.data?.map((item) => (
            <li key={`${item.id}-${item.starts_at}`} className="rounded-lg bg-white p-3 shadow-sm">
              <span className="text-sm text-slate-500">
                {formatDay(item.starts_at)} · {formatTime(item.starts_at)}–{formatTime(item.ends_at)}
              </span>
              <p>{item.title}</p>
            </li>
          ))}
        </ul>
      </section>

      <section>
        <h2 className="mb-2 font-medium">Free time</h2>
        <ul className="flex flex-col gap-1 text-sm">
          {freeSlots.data?.map((slot) => (
            <li key={slot.starts_at} className="text-slate-700">
              {formatDay(slot.starts_at)} {formatTime(slot.starts_at)}–{formatTime(slot.ends_at)} ({slot.minutes} min)
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
