// ExportDataSection.tsx — "Export my data" on the You page: downloads one ZIP of readable JSON files.
// Called by: pages/SettingsPage.tsx.  Calls: api/pilotApi.ts (GET /me/export).
// Tested in: components/account/ExportDataSection.test.tsx.
// The ZIP holds my goals with their steps, my calendar (work sessions and my own events), what AIm
// remembers about me, the list of my notes (not the files) and my chat titles. Teammates' data is never in it.
import { useState } from "react";
import { meApi } from "../../api/pilotApi";

function todayName(): string {
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `aim-export-${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}.zip`;
}

export function ExportDataSection() {
  const [state, setState] = useState<"idle" | "busy" | "done" | "error">("idle");

  const download = async () => {
    setState("busy");
    try {
      const blob = await meApi.exportData();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = todayName();
      a.click();
      URL.revokeObjectURL(url);
      setState("done");
    } catch {
      setState("error");
    }
  };

  return (
    <section aria-labelledby="export-data-heading" className="flex flex-col gap-2 rounded-2xl border border-border bg-surface p-4">
      <h2 id="export-data-heading" className="font-semibold">
        Export my data
      </h2>
      <p className="text-sm text-muted">
        One ZIP file with your goals and plans, calendar, what AIm remembers about you, your notes list and chat titles,
        as readable JSON. Only your own data, never a teammate&apos;s.
      </p>
      <button
        onClick={download}
        disabled={state === "busy"}
        className="min-h-11 self-start rounded-xl border border-border px-4 text-sm font-medium disabled:opacity-60"
      >
        {state === "busy" ? "Preparing…" : "Download my data (ZIP)"}
      </button>
      <div role="status" className="text-sm">
        {state === "done" && <span className="text-muted">Downloaded. Check your downloads folder.</span>}
        {state === "error" && (
          <span className="text-care-ink">The export couldn&apos;t be made just now. Please try again.</span>
        )}
      </div>
    </section>
  );
}
