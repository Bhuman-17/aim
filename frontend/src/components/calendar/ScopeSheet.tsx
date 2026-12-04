// ScopeSheet.tsx — After dragging a repeating event: move only this one, or all of them? Esc = cancel.
// A bottom sheet on phones, a centred dialog on laptops.
// Called by: pages/CalendarPage.tsx.  Tested in: components/calendar/ItemSheet.test.tsx.
import { useEffect } from "react";

interface Props {
  title: string;
  onChoose: (scope: "this" | "all" | null) => void;
}

export function ScopeSheet({ title, onChoose }: Props) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onChoose(null);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onChoose]);

  return (
    <div className="fixed inset-0 z-40 flex items-end justify-center bg-ink/30 md:items-center" onClick={() => onChoose(null)}>
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="scope-title"
        onClick={(e) => e.stopPropagation()}
        className="flex w-full max-w-md flex-col gap-3 rounded-t-2xl bg-surface p-5 pb-8 shadow-lg md:rounded-2xl md:pb-5"
      >
        <h2 id="scope-title" className="text-lg font-semibold">
          “{title}” repeats
        </h2>
        <p className="text-sm text-muted">Move only this one, or every time it happens (same days, new time)?</p>
        <button autoFocus onClick={() => onChoose("this")} className="min-h-11 rounded-xl bg-accent px-4 font-medium text-white">
          Only this one
        </button>
        <button onClick={() => onChoose("all")} className="min-h-11 rounded-xl border border-border px-4 font-medium">
          All of them
        </button>
        <button onClick={() => onChoose(null)} className="min-h-11 rounded-xl px-4 text-muted hover:bg-routine">
          Cancel
        </button>
      </div>
    </div>
  );
}
