// chatTranscript.test.ts — A saved transcript is drawn again in order: answered question cards keep the
// picks, a plan followed by "change this" shows as changed, a booked plan as booked, an open plan stays open.
import { expect, test } from "vitest";
import type { ChatItem, Question } from "../types/api";
import { answerLabel, entriesFromItems, picksFor } from "./chatTranscript";

const at = "2026-12-10T10:00:00Z";
const q: Question = {
  id: "travellers",
  text: "Who is going?",
  kind: "choice",
  allow_free_text: true,
  multi_select: true,
  options: [
    { label: "Kids", value: "kids" },
    { label: "Grandparents", value: "grandparents" },
  ],
};
const plan = (title: string) => ({ title, steps: [], sessions: [] });

test("rebuilds the conversation in order with the answers picked", () => {
  let n = 0;
  const items: ChatItem[] = [
    { kind: "user", payload: { text: "Plan a Dubai trip" }, at },
    { kind: "picked_up", payload: { facts: [{ key: "destination", value: "Dubai" }] }, at },
    { kind: "questions", payload: { questions: [q], round: 1 }, at },
    { kind: "answers", payload: { answers: { travellers: "kids, grandparents" } }, at },
    { kind: "plan", payload: plan("First"), at },
    { kind: "user", payload: { text: "Make it cheaper", change_request: true }, at },
    { kind: "assistant", payload: { text: "Here is a cheaper version." }, at },
    { kind: "plan", payload: plan("Cheaper"), at },
    { kind: "booked", payload: { goal_id: "g1" }, at },
    { kind: "plan", payload: plan("Open"), at },
  ];
  const out = entriesFromItems(items, () => n++);
  expect(out.entries.map((e) => (e.type === "plan" ? `plan:${e.outcome}:${e.plan.title}` : e.type))).toEqual([
    "text",
    "answered",
    "plan:changed:First",
    "text",
    "text",
    "plan:booked:Cheaper",
  ]);
  const answered = out.entries[1];
  expect(answered.type === "answered" && answered.answers.travellers).toBe("kids, grandparents");
  expect(out.openPlan?.title).toBe("Open");
  expect(out.openQuestions).toBeNull();
  expect(out.pickedUp).toEqual([{ key: "destination", value: "Dubai" }]);
});

test("an unanswered question card stays open", () => {
  const out = entriesFromItems([{ kind: "questions", payload: { questions: [q] }, at }], () => 0);
  expect(out.openQuestions).toEqual([q]);
  expect(out.entries).toEqual([]);
});

test("picks and labels for multi-select and typed answers", () => {
  expect(picksFor(q, "kids, grandparents")).toEqual(["kids", "grandparents"]);
  expect(answerLabel(q, "kids, my uncle")).toBe("Kids, my uncle");
  expect(answerLabel(q, undefined)).toBe("–");
});
