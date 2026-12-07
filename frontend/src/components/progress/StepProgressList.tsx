// StepProgressList.tsx — Each step of a plan: a progress bar with hours done of its estimate.
// Called by: pages/DashboardPage.tsx.  Calls: ChartFrame.  Tested in: pages/DashboardPage.test.tsx.
// Plain HTML bars (a single series): the value is written next to every bar, never colour alone.
import type { StepProgress } from "../../types/api";
import { ChartFrame } from "./ChartFrame";
import { minutesText } from "./format";

export function StepProgressList({ steps }: { steps: StepProgress[] }) {
  return (
    <ChartFrame title="Steps" subtitle="Time done of each step's estimate">
      <ol className="flex flex-col gap-3">
        {steps.map((s) => (
          <li key={s.position} className="flex flex-col gap-1">
            <div className="flex items-baseline justify-between gap-3 text-sm">
              <span className="min-w-0 truncate">
                <span className="text-muted">{s.position}.</span> {s.title}
              </span>
              <span className="shrink-0 tabular-nums text-muted">
                {minutesText(s.done_minutes)} of {minutesText(s.est_minutes)}
              </span>
            </div>
            <div
              role="progressbar"
              aria-label={s.title}
              aria-valuenow={s.percent}
              aria-valuemin={0}
              aria-valuemax={100}
              className="h-2 overflow-hidden rounded-full bg-accent-soft"
            >
              <div
                className={`h-full rounded-full ${s.percent >= 100 ? "bg-success" : "bg-accent"}`}
                style={{ width: `${s.percent}%` }}
              />
            </div>
          </li>
        ))}
      </ol>
    </ChartFrame>
  );
}
