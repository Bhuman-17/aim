// InsightsParts.tsx — The smaller Insights cards (design V2Insights): KPI cards, life balance (planned vs
// done per area this week), "Am I on track?" per plan, the 12-week consistency heatmap with streak, and the
// next-30-days deadlines. Every number comes from GET /progress; utils/insights.ts only counts and formats.
// Each card says its numbers in words or a table too (never colour alone).
// Called by: pages/DashboardPage.tsx.  Calls: utils/insights.ts, content/areas.ts, components/common/AreaTag.tsx.
// Tested in: pages/DashboardPage.test.tsx, utils/insights.test.ts.
import { Link } from "react-router";
import { AREA_COLOURS, hoursText } from "../../content/areas";
import type { AreaWeek, GoalProgress } from "../../types/api";
import { deadlines, heatLevel, heatWeeks, type Kpi } from "../../utils/insights";
import { useAreaName } from "../common/AreaTag";
import { dayText } from "../progress/format";
import { forecastText, statusText } from "./DeviationChart";

const card = "rounded-2xl border border-border bg-surface p-4";
const KPI_TONE: Record<Kpi["tone"], string> = { good: "text-success-ink", warning: "text-warning-ink", neutral: "text-muted" };

export function KpiCards({ items }: { items: Kpi[] }) {
  return (
    <section aria-label="This week in numbers" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      {items.map((k, i) => (
        <div key={k.label} data-testid="kpi" className={`aim-up aim-d${Math.min(i + 1, 4)} ${card}`}>
          <p className="text-xs font-semibold text-muted">{k.label}</p>
          <p className="font-display mt-1 text-2xl font-semibold text-ink tabular-nums">{k.value}</p>
          <p className={`mt-0.5 text-xs ${KPI_TONE[k.tone]}`}>{k.sub}</p>
        </div>
      ))}
    </section>
  );
}

export function LifeBalance({ areas }: { areas: AreaWeek[] }) {
  const name = useAreaName();
  const max = Math.max(60, ...areas.map((a) => Math.max(a.planned_minutes, a.done_minutes)));
  return (
    <section id="balance" aria-labelledby="balance-h" className={`${card} flex flex-col gap-3`}>
      <div>
        <h2 id="balance-h" className="font-semibold">Life balance · hours per area</h2>
        <p className="text-sm text-muted">Planned vs done, this week</p>
      </div>
      {areas.length === 0 ? (
        <p className="text-sm text-muted">Nothing booked this week yet.</p>
      ) : (
        <>
          <ul className="flex h-44 items-end justify-around gap-2" aria-label="Hours per area">
            {areas.map((a) => {
              const c = AREA_COLOURS[a.area];
              return (
                <li key={a.area} className="flex min-w-0 flex-1 flex-col items-center gap-1">
                  <span className="text-xs tabular-nums text-ink-soft">
                    {hoursText(a.done_minutes)} / {hoursText(a.planned_minutes)}
                  </span>
                  <span className="flex h-28 items-end gap-1" aria-hidden>
                    <span className="aim-grow block w-3 rounded-t sm:w-4" style={{ height: `${(a.planned_minutes / max) * 100}%`, background: c.main, opacity: 0.3 }} />
                    <span className="aim-grow block w-3 rounded-t sm:w-4" style={{ height: `${(a.done_minutes / max) * 100}%`, background: c.main }} />
                  </span>
                  <span className="max-w-full truncate text-xs font-semibold" style={{ color: c.ink }}>
                    {name(a.area)}
                  </span>
                </li>
              );
            })}
          </ul>
          <p className="text-xs text-muted">Light bar: planned · dark bar: done</p>
        </>
      )}
    </section>
  );
}

export function OnTrack({ goals }: { goals: GoalProgress[] }) {
  return (
    <section aria-labelledby="track-h" className={`${card} flex flex-col gap-2`}>
      <h2 id="track-h" className="font-semibold">Am I on track?</h2>
      {goals.length === 0 ? (
        <p className="text-sm text-muted">No plans yet.</p>
      ) : (
        <ul className="flex flex-col gap-1">
          {goals.map((g) => {
            const s = statusText(g);
            const c = AREA_COLOURS[g.area ?? "personal"].main;
            return (
              <li key={g.goal_id}>
                <Link to={`/plans/${g.goal_id}`} className="block rounded-lg p-2 text-ink no-underline hover:bg-routine">
                  <span className="flex items-baseline justify-between gap-2">
                    <span className="truncate text-sm font-medium">{g.title}</span>
                    <span className={`flex-none text-xs font-semibold ${s.tone}`}>
                      {s.text.split(" · ")[0]} · {Math.floor(g.percent)}%
                    </span>
                  </span>
                  <span className="mt-1.5 block h-1.5 overflow-hidden rounded-full bg-routine" aria-hidden>
                    <span className="aim-bar block h-full rounded-full" style={{ width: `${Math.min(100, g.percent)}%`, background: c }} />
                  </span>
                  <span className="mt-1 block text-xs text-muted">{forecastText(g)}</span>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

const SHADES = ["#EEF0F6", "#C7D2FE", "#818CF8", "#4F46E5"];

export function Heatmap({ days, streak }: { days: { day: string; minutes: number }[]; streak: number }) {
  const weeks = heatWeeks(days);
  const active = days.filter((d) => d.minutes > 0).length;
  return (
    <section aria-labelledby="heat-h" className={`${card} flex flex-col gap-3`}>
      <div>
        <h2 id="heat-h" className="font-semibold">Consistency · last 12 weeks</h2>
        <p className="text-sm text-muted">
          Work done per day · {streak}-day streak
        </p>
      </div>
      <div
        role="img"
        aria-label={`Work done on ${active} of the last ${days.length} days; current streak ${streak} days.`}
        className="flex gap-1 overflow-x-auto"
      >
        {weeks.map((week, w) => (
          <div key={w} className="flex flex-col gap-1">
            {week.map((d, i) =>
              d ? (
                <span
                  key={d.day}
                  title={`${dayText(d.day)}: ${hoursText(d.minutes)}`}
                  className="aim-pop block size-3 rounded-sm sm:size-3.5"
                  style={{ background: SHADES[heatLevel(d.minutes)], animationDelay: `${w * 25}ms` }}
                />
              ) : (
                <span key={`pad-${i}`} className="block size-3 sm:size-3.5" />
              ),
            )}
          </div>
        ))}
      </div>
      <p className="flex items-center gap-1 text-xs text-muted" aria-hidden>
        Less
        {SHADES.map((c) => (
          <span key={c} className="inline-block size-3 rounded-sm" style={{ background: c }} />
        ))}
        More
      </p>
    </section>
  );
}

export function Deadlines({ goals, today }: { goals: GoalProgress[]; today: Date }) {
  const soon = deadlines(goals, today);
  return (
    <section aria-labelledby="dl-h" className={`${card} flex flex-col gap-2`}>
      <h2 id="dl-h" className="font-semibold">Coming up · next 30 days</h2>
      {soon.length === 0 ? (
        <p className="text-sm text-muted">No deadlines in the next 30 days.</p>
      ) : (
        <ol className="flex flex-col">
          {soon.map(({ goal, inDays }) => (
            <li key={goal.goal_id} className="flex items-center gap-3 border-l-2 py-2 pl-3" style={{ borderColor: AREA_COLOURS[goal.area ?? "personal"].main }}>
              <span className="min-w-0 flex-1 truncate text-sm font-medium">{goal.title}</span>
              <span className="flex-none text-xs text-muted">
                {inDays === 0 ? "today" : inDays === 1 ? "tomorrow" : `in ${inDays} days`} · {dayText(new Date(goal.deadline).toLocaleDateString("en-CA"))}
              </span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
