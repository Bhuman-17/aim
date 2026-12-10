// ChatReplan.tsx — The re-plan from chat ("I'm sick today, clear everything", "I missed two days"):
// the same Approve / Reject / Undo card as the calendar, under the reply that explains it.
// Called by: pages/ChatPage.tsx.  Tested in: pages/ChatPage.test.tsx.
// Every time shown comes from the backend replanner skill; nothing moves until Approve (approval_mode "ask").
import { useState } from "react";
import { usePlanChangeAction } from "../../hooks/usePilotData";
import type { PlanChange } from "../../types/api";
import { ReplanCard } from "../calendar/ReplanCard";

export function ChatReplan({ change, onClose }: { change: PlanChange; onClose: () => void }) {
  const [current, setCurrent] = useState(change);
  const [notice, setNotice] = useState<string | null>(null);
  const action = usePlanChangeAction();
  const act = (what: "approve" | "reject" | "undo") =>
    action.mutate(
      { id: current.id, action: what },
      { onSuccess: setCurrent, onError: (e) => setNotice(e.message) },
    );
  return (
    <div className="flex flex-col gap-2">
      <ReplanCard
        change={current}
        busy={action.isPending}
        onApprove={() => act("approve")}
        onReject={() => act("reject")}
        onUndo={() => act("undo")}
        onClose={onClose}
      />
      {notice && (
        <p role="alert" className="rounded-lg bg-care px-3 py-2 text-sm text-care-ink">
          {notice}
        </p>
      )}
    </div>
  );
}
