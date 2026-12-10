// FeedbackButtons.tsx — 👍 / 👎 under a plan or an answer. 👍 sends just the rating. 👎 opens a short
// form: an optional note, and a clear line that sending shares this plan (or your message and AIm's
// reply) with AIm's reviewers. Nothing is shared until the user taps Send.
// Called by: components/chat/PlanPreviewCard.tsx, pages/ChatPage.tsx.  Calls: api/pilotApi.ts (POST /feedback).
// Tested in: components/chat/FeedbackButtons.test.tsx.
import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { feedbackApi } from "../../api/pilotApi";
import type { FeedbackIn } from "../../types/api";

const thumb = "flex min-h-11 min-w-11 items-center justify-center rounded-xl border border-border text-lg hover:border-accent";

export function FeedbackButtons({ kind, excerpt }: { kind: FeedbackIn["kind"]; excerpt: string }) {
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState("");
  const send = useMutation({ mutationFn: (feedback: FeedbackIn) => feedbackApi.send(feedback) });
  const what = kind === "plan" ? "this plan" : "your message and AIm's reply";

  if (send.isSuccess) {
    return (
      <p role="status" className="text-xs text-muted">
        Thanks for the feedback.
      </p>
    );
  }
  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center gap-2" role="group" aria-label={kind === "plan" ? "Rate this plan" : "Rate this answer"}>
        <button type="button" aria-label="Helpful" disabled={send.isPending} onClick={() => send.mutate({ kind, rating: "up" })} className={thumb}>
          <span aria-hidden="true">👍</span>
        </button>
        <button type="button" aria-label="Not helpful" aria-expanded={open} onClick={() => setOpen(!open)} className={thumb}>
          <span aria-hidden="true">👎</span>
        </button>
      </div>
      {open && (
        <form
          className="flex flex-col gap-2 rounded-xl border border-border p-3"
          onSubmit={(e) => {
            e.preventDefault();
            send.mutate({ kind, rating: "down", excerpt: excerpt.slice(0, 4000), note: note.trim().slice(0, 1000) });
          }}
        >
          <label className="flex flex-col gap-1 text-sm">
            What was wrong? (optional)
            <textarea value={note} onChange={(e) => setNote(e.target.value)} maxLength={1000} rows={2} className="rounded-xl border border-border bg-surface p-2" />
          </label>
          <p className="text-xs text-muted">Sending shares {what} with AIm's reviewers so they can fix it.</p>
          <div className="flex gap-2">
            <button type="submit" disabled={send.isPending} className="min-h-11 rounded-xl bg-accent px-4 text-sm font-semibold text-white disabled:opacity-50">
              Send
            </button>
            <button type="button" onClick={() => setOpen(false)} className="min-h-11 rounded-xl border border-border px-4 text-sm">
              Cancel
            </button>
          </div>
          {send.error && <p className="text-sm text-care-ink">{send.error.message}</p>}
        </form>
      )}
    </div>
  );
}
