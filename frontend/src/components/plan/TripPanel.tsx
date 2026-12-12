// TripPanel.tsx — A travel plan's extras on its Overview (design V2PlanDetail): "Day by day" with the
// Open-Meteo forecast per day, the map (Leaflet + OpenStreetMap, numbered day pins and a route; lazy chunk)
// with each stop also named in its day's row, and the money line (1 AED = ₹25.2 · 11 Dec; your budget in local money).
// Every number comes from the server (OpenStreetMap, Open-Meteo, Frankfurter, the user's own budget);
// a part the server couldn't find is left out with a plain note.
// Called by: pages/GoalDetailPage.tsx (Overview tab, itinerary or travel plans).
// Calls: hooks/usePilotData.ts (useTrip: GET /goals/{id}/trip), components/plan/TripMap.tsx (lazy).
// Tested in: components/plan/TripPanel.test.tsx, e2e/trip.spec.ts.
import { lazy, Suspense } from "react";
import { useTrip } from "../../hooks/usePilotData";
import type { Trip, TripDay, TripMoney } from "../../types/api";
import { formatDay } from "../../utils/time";
import { ErrorBoundary } from "../common/ErrorBoundary";

const TripMap = lazy(() => import("./TripMap"));

const card = "rounded-2xl border border-border bg-surface p-4";
const rupees = (n: number) => `₹${n.toLocaleString("en-IN")}`;
/** "2026-12-25" → "Fri, 25 Dec" in the browser's language, read at local noon (no time-zone slip). */
export const dayText = (d: string) => formatDay(`${d}T12:00:00`);

export function rateText(m: TripMoney): string {
  const per = m.inr_per_unit >= 10 ? m.inr_per_unit.toFixed(1) : m.inr_per_unit.toFixed(2);
  return `1 ${m.code} = ₹${per} · ${dayText(m.date)}`;
}

export function weatherText(day: TripDay): string | null {
  if (!day.weather) return null;
  const rain = day.weather.rain === null ? "" : ` · ${day.weather.rain}% rain`;
  return `${day.weather.max}° / ${day.weather.min}°${rain}`;
}

export function TripPanel({ goalId }: { goalId: string }) {
  const trip = useTrip(goalId, true);
  if (trip.isPending) {
    return (
      <div className={`${card} flex flex-col gap-3`} aria-busy="true">
        <p role="status" className="text-sm text-muted">
          Finding your places on the map…
        </p>
        <div className="h-64 animate-pulse rounded-xl bg-routine motion-reduce:animate-none" />
      </div>
    );
  }
  if (trip.error) return <p className={`${card} text-sm text-muted`}>The map and weather couldn't load right now.</p>;
  if (!trip.data) return null;
  return <TripDetails trip={trip.data} />;
}

const DAY_LABEL = /^\s*day\s*(\d+)\s*[:\-–—.,)]?\s*/i;

/** The day's number in the same badge as its map pin. */
function DayNumber({ title }: { title: string }) {
  const n = DAY_LABEL.exec(title)?.[1];
  if (!n) return null;
  return (
    <span className="aim-trip-pin-inline mt-0.5">
      <span className="sr-only">Day </span>
      {n}
    </span>
  );
}

export function TripDetails({ trip }: { trip: Trip }) {
  const place = trip.place ?? "your trip";
  const pinOf = (d: TripDay) => trip.pins.find((p) => p.title === d.title);
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-4 lg:grid-cols-2">
      {(trip.days.length > 0 || trip.money) && (
      <div className="flex min-w-0 flex-col gap-4">
      {trip.days.length > 0 && (
        <section aria-labelledby="trip-days" className={card}>
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 id="trip-days" className="font-semibold">
              Day by day
            </h2>
            <span className="text-xs text-muted">Weather: Open-Meteo forecast</span>
          </div>
          <ol className="mt-3 flex flex-col divide-y divide-border">
            {trip.days.map((d) => (
              <li key={d.position} className="flex items-start justify-between gap-3 py-2" data-testid="trip-day">
                <div className="flex min-w-0 items-start gap-2.5">
                  <DayNumber title={d.title} />
                  <div className="min-w-0">
                  {d.date && <p className="text-xs font-medium text-muted">{dayText(d.date)}</p>}
                  <p className="text-sm text-ink">{d.title.replace(DAY_LABEL, "")}</p>
                  {pinOf(d) && <p className="text-xs text-muted">On the map: {pinOf(d)?.place}</p>}
                  </div>
                </div>
                <p className="shrink-0 text-right text-sm tabular-nums text-ink">
                  {weatherText(d) ?? <span className="text-xs text-muted">No forecast yet</span>}
                </p>
              </li>
            ))}
          </ol>
          {trip.forecast_note && <p className="mt-2 text-xs text-muted">{trip.forecast_note}</p>}
        </section>
      )}

      {trip.money && (
        <section aria-labelledby="trip-money" className={`${card} flex-1`}>
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 id="trip-money" className="font-semibold">
              Money
            </h2>
            <span className="text-xs text-muted">{rateText(trip.money)}</span>
          </div>
          {trip.money.budget_inr !== null && trip.money.budget_local !== null ? (
            <p className="mt-2 font-display text-2xl font-bold tabular-nums">
              {rupees(trip.money.budget_inr)}{" "}
              <span className="text-base font-medium text-muted">
                ≈ {trip.money.code} {trip.money.budget_local.toLocaleString("en-IN")}
              </span>
            </p>
          ) : (
            <p className="mt-2 text-sm text-muted">Add a budget to see it in {trip.money.code}.</p>
          )}
          <p className="mt-1 text-xs text-muted">
            Rate from{" "}
            <a href="https://frankfurter.dev" target="_blank" rel="noreferrer" className="underline">
              Frankfurter
            </a>{" "}
            on the date shown; your bank's rate will differ a little.
          </p>
        </section>
      )}
      </div>
      )}

      <section aria-labelledby="trip-map" className={`${card} flex flex-col gap-3`}>
        <h2 id="trip-map" className="font-semibold">
          Map
        </h2>
        {trip.found && trip.lat !== null && trip.lon !== null ? (
          <>
            <ErrorBoundary fallback={<p className="text-sm text-muted">The map couldn't load.</p>}>
              <Suspense fallback={<div className="h-64 animate-pulse rounded-xl bg-routine motion-reduce:animate-none" />}>
                <TripMap lat={trip.lat} lon={trip.lon} pins={trip.pins} place={place} />
              </Suspense>
            </ErrorBoundary>
            {trip.pins.length === 0 && (
              <p className="text-sm text-muted">The day plans don't name places the map could find.</p>
            )}
            <p className="text-xs text-muted">
              Map data ©{" "}
              <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer" className="underline">
                OpenStreetMap contributors
              </a>
              , drawn by{" "}
              <a href="https://openfreemap.org" target="_blank" rel="noreferrer" className="underline">
                OpenFreeMap
              </a>{" "}
              (OpenMapTiles). Places are found by OpenStreetMap search and may be approximate.
            </p>
          </>
        ) : (
          <p className="text-sm text-muted">Couldn't find {place} on the map.</p>
        )}
      </section>
    </div>
  );
}
