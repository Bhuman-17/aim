// PlannedActualChart.tsx — Per week: hours booked (plan) vs hours you actually did.
// Called by: pages/DashboardPage.tsx.  Calls: recharts, ChartFrame.  Tested in: pages/DashboardPage.test.tsx.
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { WeekBar } from "../../types/api";
import { ChartFrame } from "./ChartFrame";
import { PLAN, YOU, dayText, hoursTick, minuteTicks, minutesText } from "./format";

export function PlannedActualChart({ weeks, title, subtitle }: { weeks: WeekBar[]; title?: string; subtitle?: string }) {
  const ticks = minuteTicks(Math.max(0, ...weeks.map((w) => Math.max(w.planned, w.actual))));
  return (
    <ChartFrame
      title={title ?? "Planned vs done"}
      subtitle={subtitle ?? "Hours per week"}
      legend={[
        { label: "Planned", color: PLAN },
        { label: "Done", color: YOU },
      ]}
      table={{
        head: ["Week of", "Planned", "Done"],
        rows: weeks.map((w) => [dayText(w.week_start), minutesText(w.planned), minutesText(w.actual)]),
      }}
    >
      {weeks.length === 0 ? (
        <p className="py-8 text-center text-sm text-muted">No sessions yet.</p>
      ) : (
        <div className="h-56 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={weeks} margin={{ top: 8, right: 12, bottom: 0, left: 0 }} barGap={2} barCategoryGap="30%">
              <CartesianGrid stroke="var(--color-border)" vertical={false} />
              <XAxis dataKey="week_start" tickFormatter={dayText} tick={{ fontSize: 12, fill: "var(--color-muted)" }} tickLine={false} axisLine={{ stroke: "var(--color-border)" }} />
              <YAxis ticks={ticks} domain={[0, ticks[ticks.length - 1]]} tickFormatter={hoursTick} tick={{ fontSize: 12, fill: "var(--color-muted)" }} tickLine={false} axisLine={false} width={48} allowDecimals={false} />
              <Tooltip
                cursor={{ fill: "var(--color-accent-soft)" }}
                formatter={(value: number, name: string) => [minutesText(value), name === "planned" ? "Planned" : "Done"]}
                labelFormatter={(week: string) => `Week of ${dayText(week)}`}
                contentStyle={{ borderRadius: 12, borderColor: "var(--color-border)", fontSize: 13 }}
              />
              <Bar dataKey="planned" fill={PLAN} radius={[4, 4, 0, 0]} maxBarSize={24} isAnimationActive={false} />
              <Bar dataKey="actual" fill={YOU} radius={[4, 4, 0, 0]} maxBarSize={24} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </ChartFrame>
  );
}
