// WorkloadChart.tsx — Who carries how much: per member, hours assigned (steps' estimates) vs hours done.
// Called by: pages/TeamPage.tsx (inside an ErrorBoundary).  Calls: recharts, progress/ChartFrame.
// Tested in: pages/TeamPage.test.tsx.
// Same colours as the Progress screen: "Assigned" = plan teal, "Done" = accent. A table view is included.
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Workload } from "../../types/api";
import { ChartFrame } from "../progress/ChartFrame";
import { PLAN, YOU, hoursTick, minuteTicks, minutesText } from "../progress/format";

export function WorkloadChart({ workload }: { workload: Workload[] }) {
  const ticks = minuteTicks(Math.max(0, ...workload.map((w) => Math.max(w.estimate_minutes, w.done_minutes))));
  return (
    <ChartFrame
      title="Workload"
      subtitle="Hours assigned and done, per person"
      legend={[
        { label: "Assigned", color: PLAN },
        { label: "Done", color: YOU },
      ]}
      table={{
        head: ["Person", "Steps", "Assigned", "Still booked", "Done"],
        rows: workload.map((w) => [w.name, w.steps, minutesText(w.estimate_minutes), minutesText(w.booked_minutes), minutesText(w.done_minutes)]),
      }}
    >
      {workload.length === 0 ? (
        <p className="py-8 text-center text-sm text-muted">Share a goal to see who does what.</p>
      ) : (
        <div className="w-full" style={{ height: Math.max(140, workload.length * 56 + 40) }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={workload} layout="vertical" margin={{ top: 4, right: 16, bottom: 0, left: 0 }} barGap={2} barCategoryGap="28%">
              <CartesianGrid stroke="var(--color-border)" horizontal={false} />
              <XAxis type="number" ticks={ticks} domain={[0, ticks[ticks.length - 1]]} tickFormatter={hoursTick} tick={{ fontSize: 12, fill: "var(--color-muted)" }} tickLine={false} axisLine={false} />
              <YAxis type="category" dataKey="name" width={96} tick={{ fontSize: 12, fill: "var(--color-ink)" }} tickLine={false} axisLine={{ stroke: "var(--color-border)" }} />
              <Tooltip
                cursor={{ fill: "var(--color-accent-soft)" }}
                formatter={(value: number, name: string) => [minutesText(value), name === "estimate_minutes" ? "Assigned" : "Done"]}
                contentStyle={{ borderRadius: 12, borderColor: "var(--color-border)", fontSize: 13 }}
              />
              <Bar dataKey="estimate_minutes" fill={PLAN} radius={[0, 4, 4, 0]} maxBarSize={20} isAnimationActive={false} />
              <Bar dataKey="done_minutes" fill={YOU} radius={[0, 4, 4, 0]} maxBarSize={20} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </ChartFrame>
  );
}
