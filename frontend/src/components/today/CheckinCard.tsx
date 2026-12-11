// CheckinCard.tsx — The Sunday check-in on Today (design V2Today, dark card "SUNDAY CHECK-IN · LAST WEEK"):
// shown Sunday to Tuesday when the backend sends progress.checkin; the sentence is counted by
// utils/insights.ts from skills/weekly_checkin.py numbers. Links to Insights for the full picture.
// Called by: pages/HomePage.tsx.  Calls: utils/insights.ts, components/common/AreaTag.tsx.
// Tested in: components/today/LifeGlance.test.tsx.
import { Link } from "react-router";
import type { Checkin } from "../../types/api";
import { checkinLine } from "../../utils/insights";
import { useAreaName } from "../common/AreaTag";

export function CheckinCard({ checkin }: { checkin: Checkin }) {
  const name = useAreaName();
  const thisWeek = new Date().getDay() === 0;
  return (
    <section aria-labelledby="checkin-h" className="aim-up aim-d4 flex flex-col gap-2 rounded-2xl bg-ink p-5 text-white">
      <h2 id="checkin-h" className="text-xs font-semibold tracking-wider text-indigo-200">
        SUNDAY CHECK-IN · {thisWeek ? "THIS WEEK" : "LAST WEEK"}
      </h2>
      <p className="font-display text-lg leading-snug">{checkinLine(checkin, name)}</p>
      <Link to="/insights" className="inline-flex min-h-11 items-center self-start text-sm text-indigo-200 underline">
        Read the full check-in →
      </Link>
    </section>
  );
}
