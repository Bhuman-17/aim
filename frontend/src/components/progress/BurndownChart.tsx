// BurndownChart.tsx — Work left (hours) day by day: your line vs the ideal line down to the deadline.
// Called by: pages/DashboardPage.tsx.  Calls: recharts, ChartFrame.  Tested in: pages/DashboardPage.test.tsx.
// Ideal = straight from the total to 0 at the deadline (computed by the backend). Your line stops today.
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { BurnPoint } from "../../types/api";
import { ChartFrame } from "./ChartFrame";
import { PLAN, YOU, dayText, hoursTick, minuteTicks, minutesText } from "./format";

export function BurndownChart({ points }: { points: BurnPoint[] }) {
  const today = [...points].reverse().find((p) => p.actual !== null);
  const ticks = minuteTicks(Math.max(0, ...points.map((p) => Math.max(p.ideal, p.actual ?? 0))));
  return (
    <ChartFrame
      title="Work left"
      subtitle={today ? `${minutesText(today.actual ?? 0)} left on ${dayText(today.day)}` : "Starts with your first session"}
      legend={[
        { label: "You", color: YOU },
        { label: "Ideal", color: PLAN, dashed: true },
      ]}
      table={{
        head: ["Day", "You", "Ideal"],
        rows: points.map((p) => [dayText(p.day), p.actual === null ? "–" : minutesText(p.actual), minutesText(p.ideal)]),
      }}
    >
      <div className="h-56 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={points} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="var(--color-border)" vertical={false} />
            <XAxis dataKey="day" tickFormatter={dayText} tick={{ fontSize: 12, fill: "var(--color-muted)" }} tickLine={false} axisLine={{ stroke: "var(--color-border)" }} minTickGap={24} />
            <YAxis ticks={ticks} domain={[0, ticks[ticks.length - 1]]} tickFormatter={hoursTick} tick={{ fontSize: 12, fill: "var(--color-muted)" }} tickLine={false} axisLine={false} width={48} allowDecimals={false} />
            <Tooltip
              formatter={(value: number, name: string) => [minutesText(value), name === "actual" ? "You" : "Ideal"]}
              labelFormatter={(day: string) => dayText(day)}
              contentStyle={{ borderRadius: 12, borderColor: "var(--color-border)", fontSize: 13 }}
            />
            <Line type="linear" dataKey="ideal" stroke={PLAN} strokeWidth={2} strokeDasharray="6 4" dot={false} isAnimationActive={false} />
            <Line
              type="linear"
              dataKey="actual"
              stroke={YOU}
              strokeWidth={2}
              strokeLinecap="round"
              strokeLinejoin="round"
              dot={false}
              activeDot={{ r: 5, stroke: "var(--color-surface)", strokeWidth: 2 }}
              connectNulls={false}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </ChartFrame>
  );
}
