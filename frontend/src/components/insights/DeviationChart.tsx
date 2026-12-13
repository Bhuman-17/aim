// DeviationChart.tsx — Insights "Plan vs actual" (design V2Insights): one chart per plan, picked with chips.
// Ideal line (dashed) from start to deadline, actual progress (solid, the area colour), the gap between them
// shaded, a "Today" line, a dotted forecast to the backend's forecast_finish, the status in words
// ("Slightly behind · 11 points"), the forecast sentence, and the fix button: "Preview a catch-up" → the
// proposed change (ReplanCard) to approve or reject. Every value is from GET /progress (skills/progress.py,
// skills/life_areas.py); this file only turns them into SVG coordinates. "Show as table" lists the numbers.
// Called by: pages/DashboardPage.tsx.  Calls: hooks/useProgress.ts, hooks/usePilotData.ts, content/areas.ts,
// components/progress/ChartFrame.tsx, components/calendar/ReplanCard.tsx.  Tested in: pages/DashboardPage.test.tsx.
import { useLayoutEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { AREA_COLOURS } from "../../content/areas";
import { usePlanChangeAction } from "../../hooks/usePilotData";
import { useCatchUp } from "../../hooks/useProgress";
import type { GoalProgress, PlanChange } from "../../types/api";
import { ReplanCard } from "../calendar/ReplanCard";
import { ChartFrame } from "../progress/ChartFrame";
import { dayText } from "../progress/format";

const FIRST_WIDTH = 720; // until the box is measured
const H = 264;
const X0 = 44;
const Y0 = 226;
const Y1 = 30; // room for "Today" above the plot, so it never runs into the Start or Deadline label
const DAY = 86_400_000;

/** A calendar day as a number: "YYYY-MM-DD" as written, a full timestamp by its local date. */
const dayMs = (iso: string) => {
  if (iso.length > 10) {
    const t = new Date(iso);
    return Date.UTC(t.getFullYear(), t.getMonth(), t.getDate());
  }
  const [y, m, d] = iso.split("-").map(Number);
  return Date.UTC(y, m - 1, d);
};

/** The status in words; colour is never the only signal. */
export function statusText(g: GoalProgress): { text: string; tone: string } {
  const pts = g.points_behind ?? 0;
  if (g.pace === "done") return { text: "Done", tone: "text-success-ink" };
  if (g.at_risk) return { text: "At risk", tone: "text-danger-ink" };
  if (g.pace === "not_started") return { text: "Not started yet", tone: "text-muted" };
  if (g.pace === "behind") {
    const missed = g.sessions_missed ? ` · ${g.sessions_missed} missed` : "";
    return pts > 0
      ? { text: `${pts >= 15 ? "At risk" : "Slightly behind"} · ${pts} points${missed}`, tone: pts >= 15 ? "text-danger-ink" : "text-warning-ink" }
      : { text: `Slightly behind${missed}`, tone: "text-warning-ink" };
  }
  if (pts < 0) return { text: `On track · ahead by ${-pts} points`, tone: "text-success-ink" };
  return { text: "On track", tone: "text-success-ink" };
}

/** "At this pace you finish on 9 Feb, 8 days after the deadline." from forecast_finish (backend). */
export function forecastText(g: GoalProgress): string {
  if (g.pace === "done") return "All the work is done.";
  if (g.at_risk) return "The preparation won't be done before the trip ends. Free up time, or drop the optional steps.";
  if (!g.forecast_finish) return "The forecast shows after your first session is done.";
  const late = Math.round((dayMs(g.forecast_finish) - dayMs(g.deadline)) / DAY);
  const when = dayText(g.forecast_finish);
  if (late > 0) return `At this pace you finish on ${when}, ${late} day${late === 1 ? "" : "s"} after the deadline.`;
  if (late < 0) return `At this pace you finish on ${when}, ${-late} day${late === -1 ? "" : "s"} early.`;
  return `At this pace you finish on ${when}, right on the deadline.`;
}

export function DeviationChart({ goals }: { goals: GoalProgress[] }) {
  const [chosen, setChosen] = useState<string | null>(null);
  const g = goals.find((x) => x.goal_id === chosen) ?? goals[0];
  if (!g) return null;
  return (
    <ChartFrame
      title="Plan vs actual"
      subtitle="Where you should be (dashed) vs where you are (solid)"
      legend={[
        { label: "Plan", color: "var(--color-muted)", dashed: true },
        { label: "You", color: AREA_COLOURS[g.area ?? "personal"].main },
      ]}
      table={{
        head: ["Day", "Plan (% done)", "You (% done)"],
        rows: g.burndown
          .filter((p) => p.actual !== null)
          .map((p) => [dayText(p.day), pct(g.total_minutes, p.ideal), pct(g.total_minutes, p.actual ?? 0)]),
      }}
    >
      {goals.length > 1 && (
        <div role="group" aria-label="Plan" className="flex flex-wrap gap-2">
          {goals.map((x) => {
            const on = x.goal_id === g.goal_id;
            const c = AREA_COLOURS[x.area ?? "personal"].main;
            return (
              <button
                key={x.goal_id}
                type="button"
                aria-pressed={on}
                onClick={() => setChosen(x.goal_id)}
                className="min-h-11 max-w-[16rem] truncate rounded-full border px-4 text-sm font-semibold"
                style={on ? { background: c, borderColor: c, color: "#fff" } : { borderColor: "var(--color-border)" }}
              >
                {x.title}
              </button>
            );
          })}
        </div>
      )}
      <Plot key={g.goal_id} g={g} />
      <Verdict g={g} />
    </ChartFrame>
  );
}

const pct = (total: number, left: number) => (total > 0 ? Math.round((100 * (total - left)) / total) : 0);

/** The plot's own width in px: drawn 1:1, so the labels stay 12 px on a phone and on a wide screen. */
function useWidth() {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(FIRST_WIDTH);
  useLayoutEffect(() => {
    const el = box.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const measure = () => el.clientWidth > 0 && setWidth(el.clientWidth);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  return { box, width };
}

function Plot({ g }: { g: GoalProgress }) {
  const { box, width: W } = useWidth();
  const X1 = W - 12;
  const colour = AREA_COLOURS[g.area ?? "personal"].main;
  const start = dayMs(g.start ?? g.burndown[0]?.day ?? g.deadline);
  const end = Math.max(dayMs(g.deadline), start + DAY);
  const x = (ms: number) => X0 + ((Math.min(Math.max(ms, start), end) - start) / (end - start)) * (X1 - X0);
  const y = (frac: number) => Y0 - Math.max(0, Math.min(1.08, frac)) * (Y0 - Y1);
  const frac = (left: number) => (g.total_minutes > 0 ? (g.total_minutes - left) / g.total_minutes : 0);
  const seen = g.burndown.filter((p) => p.actual !== null);
  const pts = seen.map((p) => ({ t: dayMs(p.day), ideal: frac(p.ideal), you: frac(p.actual ?? 0) }));
  const xy = (t: number, v: number) => `${x(t).toFixed(1)},${y(v).toFixed(1)}`;
  const last = pts.at(-1);

  const actual = pts.map((p) => xy(p.t, p.you)).join(" ");
  const gap = [...pts.map((p) => xy(p.t, p.ideal)), ...[...pts].reverse().map((p) => xy(p.t, p.you))].join(" ");
  const behind = (g.points_behind ?? 0) > 0;

  let forecast: string | null = null;
  if (last && g.forecast_finish && g.pace !== "done") {
    const ff = dayMs(g.forecast_finish);
    if (ff <= end) forecast = `${xy(last.t, last.you)} ${xy(ff, 1)}`;
    else {
      const share = (end - last.t) / (ff - last.t);
      forecast = `${xy(last.t, last.you)} ${xy(end, last.you + (1 - last.you) * share)}`;
    }
  }

  return (
    <div ref={box} className="w-full min-w-0">
    <svg
      viewBox={`0 0 ${W} ${H}`}
      width={W}
      height={H}
      className="block max-w-full"
      role="img"
      aria-label={`${g.title}: progress compared with the plan. ${statusText(g).text}. ${forecastText(g)}`}
    >
      {[0, 0.5, 1].map((v) => (
        <g key={v}>
          <line x1={X0} x2={X1} y1={y(v)} y2={y(v)} stroke="var(--color-border)" strokeWidth="1" />
          <text x={X0 - 8} y={y(v) + 4} textAnchor="end" fontSize="12" fill="var(--color-muted)">
            {v * 100}%
          </text>
        </g>
      ))}
      {pts.length > 1 && <polygon points={gap} fill={behind ? "rgba(217,119,6,.14)" : "rgba(14,165,164,.12)"} />}
      <line x1={x(start)} y1={y(0)} x2={x(end)} y2={y(1)} stroke="var(--color-muted)" strokeWidth="2" strokeDasharray="6 6" />
      {forecast && <polyline points={forecast} fill="none" stroke={colour} strokeWidth="2" strokeDasharray="2 5" strokeLinecap="round" />}
      {pts.length > 1 && <polyline className="aim-draw" points={actual} fill="none" stroke={colour} strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" />}
      {last && (
        <>
          <line x1={x(last.t)} x2={x(last.t)} y1={Y1} y2={Y0} stroke="var(--color-ink)" strokeWidth="1" strokeDasharray="3 3" />
          <circle cx={x(last.t)} cy={y(last.you)} r="5" fill={colour} stroke="var(--color-surface)" strokeWidth="2" />
        </>
      )}
      <text x={X0} y={H - 10} fontSize="12" fill="var(--color-muted)">
        Start · {dayText(new Date(start).toISOString())}
      </text>
      {last && last.t > start && last.t < end && (
        <text x={Math.min(Math.max(x(last.t), X0 + 18), X1 - 18)} y={Y1 - 12} fontSize="12" textAnchor="middle" fill="var(--color-ink)" fontWeight="600">
          Today
        </text>
      )}
      <text x={X1} y={H - 10} fontSize="12" textAnchor="end" fill="var(--color-muted)">
        Deadline · {dayText(new Date(dayMs(g.deadline)).toISOString())}
      </text>
    </svg>
    </div>
  );
}

function Verdict({ g }: { g: GoalProgress }) {
  const status = statusText(g);
  const fix = useCatchUp();
  const act = usePlanChangeAction();
  const [change, setChange] = useState<PlanChange | null>(null);
  const [nothing, setNothing] = useState(false);
  const behind = g.pace === "behind" || Boolean(g.at_risk);
  const run = (action: "approve" | "reject" | "undo") =>
    change && act.mutate({ id: change.id, action }, { onSuccess: (c) => setChange(action === "reject" ? null : c) });

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border px-3 py-2">
        <div className="min-w-0">
          <p className={`text-sm font-semibold ${status.tone}`}>{status.text}</p>
          <p className="text-sm text-ink-soft">{forecastText(g)}</p>
        </div>
        {behind && g.can_catch_up && !change ? (
          <button
            type="button"
            disabled={fix.isPending}
            onClick={() => fix.mutate(g.goal_id, { onSuccess: (c) => (c ? setChange(c) : setNothing(true)) })}
            className="min-h-11 rounded-xl bg-ink px-4 text-sm font-semibold text-white disabled:opacity-60"
          >
            {fix.isPending ? "Working it out…" : "Preview a catch-up"}
          </button>
        ) : (
          <Link to={`/plans/${g.goal_id}`} className="inline-flex min-h-11 items-center rounded-xl border border-border px-4 text-sm font-semibold text-ink no-underline">
            {behind ? "Change the plan" : "Open the plan"}
          </Link>
        )}
      </div>
      {nothing && <p className="text-sm text-muted">No free time found before the deadline. Try “Change the plan” for more hours or a later date.</p>}
      {fix.isError && <p role="alert" className="text-sm text-danger-ink">That didn't work. Please try again.</p>}
      {change && (
        <ReplanCard change={change} busy={act.isPending} onApprove={() => run("approve")} onReject={() => run("reject")} onUndo={() => run("undo")} onClose={() => setChange(null)} />
      )}
    </div>
  );
}
