// AreaTag.tsx — A small coloured pill with a life area's name (the user's own name if they renamed it).
// Called by: pages/GoalsPage.tsx, pages/HomePage.tsx, pages/GoalDetailPage.tsx, pages/DashboardPage.tsx.
// Calls: content/areas.ts, hooks/usePilotData.ts (useMe for the names).  Tested in: content/areas.test.ts.
import { AREA_COLOURS, areaName } from "../../content/areas";
import { useMe } from "../../hooks/usePilotData";
import type { Area } from "../../types/api";

export function useAreaName() {
  const me = useMe();
  return (area: Area | null | undefined) => areaName(area, me.data?.preferences);
}

export function AreaTag({ area }: { area: Area | null | undefined }) {
  const name = useAreaName();
  const colours = AREA_COLOURS[area ?? "personal"];
  return (
    <span
      data-testid="area-tag"
      className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold"
      style={{ background: colours.bg, color: colours.ink }}
    >
      <span aria-hidden className="size-1.5 rounded-full" style={{ background: colours.main }} />
      {name(area)}
    </span>
  );
}
