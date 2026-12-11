// AreaPicker.tsx — On a plan page: which life area the plan belongs to (a select in the area's colour);
// changing it moves the plan (POST /goals/{id}/area) and Plans, Today and Insights refresh.
// Called by: pages/GoalDetailPage.tsx.  Calls: hooks/usePilotData.ts (useSetArea), content/areas.ts.
// Tested in: pages/GoalDetailPage.test.tsx.
import { AREA_COLOURS, AREAS } from "../../content/areas";
import { useSetArea } from "../../hooks/usePilotData";
import type { Area } from "../../types/api";
import { useAreaName } from "../common/AreaTag";

export function AreaPicker({ goalId, area }: { goalId: string; area: Area }) {
  const name = useAreaName();
  const save = useSetArea(goalId);
  const c = AREA_COLOURS[area];
  return (
    <label className="inline-flex items-center gap-2 text-sm">
      <span className="text-muted">Area</span>
      <select
        value={area}
        disabled={save.isPending}
        onChange={(e) => save.mutate(e.target.value as Area)}
        className="min-h-11 rounded-full border px-3 text-sm font-semibold"
        style={{ background: c.bg, color: c.ink, borderColor: c.main }}
      >
        {AREAS.map((a) => (
          <option key={a} value={a}>
            {name(a)}
          </option>
        ))}
      </select>
      {save.isError && <span role="alert" className="text-danger-ink">Couldn't move it.</span>}
    </label>
  );
}
