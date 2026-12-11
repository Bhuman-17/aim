// chatTranscript.ts — What the chat shows, as a list of entries: messages, question cards with the
// answers picked, earlier plan cards (booked or changed), re-plan proposals. `entriesFromItems` rebuilds
// them from the server's transcript (GET /chat/{id} items, migration 0016), so a reopened chat looks
// exactly as it did; useChat adds the same entries live.
// Called by: hooks/useChat.ts, pages/ChatPage.tsx.  Tested in: utils/chatTranscript.test.ts.
import type { ChatItem, PickedUpFact, PlanChange, PlanPreview, Question } from "../types/api";

export type ChatEntry =
  | { id: number; type: "text"; role: "user" | "assistant"; text: string }
  | { id: number; type: "answered"; questions: Question[]; answers: Record<string, string> }
  | { id: number; type: "plan"; plan: PlanPreview; outcome: "booked" | "changed" | "earlier" }
  | { id: number; type: "replan"; change: PlanChange };

export type TextEntry = Extract<ChatEntry, { type: "text" }>;

export interface Rebuilt {
  entries: ChatEntry[];
  /** The last question card if it was never answered (the server's `questions` is fresher, if any). */
  openQuestions: Question[] | null;
  /** The last plan card if nothing happened to it yet. */
  openPlan: PlanPreview | null;
  pickedUp: PickedUpFact[];
}

export function entriesFromItems(items: ChatItem[], nextId: () => number): Rebuilt {
  const entries: ChatEntry[] = [];
  let questions: Question[] | null = null;
  let plan: PlanPreview | null = null;
  let pickedUp: PickedUpFact[] = [];
  const closePlan = (outcome: "booked" | "changed" | "earlier") => {
    if (plan) entries.push({ id: nextId(), type: "plan", plan, outcome });
    plan = null;
  };

  for (const item of items) {
    const p = item.payload;
    switch (item.kind) {
      case "user":
        closePlan(p.change_request ? "changed" : "earlier");
        if (typeof p.text === "string" && p.text) entries.push({ id: nextId(), type: "text", role: "user", text: p.text });
        break;
      case "assistant":
        if (typeof p.text === "string" && p.text) entries.push({ id: nextId(), type: "text", role: "assistant", text: p.text });
        break;
      case "questions":
        questions = Array.isArray(p.questions) ? (p.questions as Question[]) : null;
        break;
      case "answers":
        if (questions) entries.push({ id: nextId(), type: "answered", questions, answers: (p.answers ?? {}) as Record<string, string> });
        questions = null;
        break;
      case "plan":
        closePlan("earlier");
        plan = p as unknown as PlanPreview;
        break;
      case "booked":
        closePlan("booked");
        break;
      case "plan_change":
        entries.push({ id: nextId(), type: "replan", change: p as unknown as PlanChange });
        break;
      case "picked_up":
        pickedUp = Array.isArray(p.facts) ? (p.facts as PickedUpFact[]) : pickedUp;
        break;
    }
  }
  return { entries, openQuestions: questions, openPlan: plan, pickedUp };
}

/** The picks behind an answer, for "Change my answers" (multi-select answers are comma-separated). */
export function picksFor(question: Question, answer: string | undefined): string[] {
  if (!answer) return [];
  if (!question.multi_select) return [answer];
  return answer.split(",").map((s) => s.trim()).filter(Boolean);
}

/** The label the user tapped, for showing an answer back (falls back to the typed text). */
export function answerLabel(question: Question, answer: string | undefined): string {
  if (!answer) return "–";
  const labels = picksFor(question, answer).map((v) => question.options.find((o) => o.value === v)?.label ?? v);
  return labels.join(", ");
}
