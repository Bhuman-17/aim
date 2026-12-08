// recentChats.test.ts — Recent chats: newest first, one entry per conversation, at most eight.
import { beforeEach, expect, test } from "vitest";
import { recentChats, rememberChat } from "./recentChats";

beforeEach(() => localStorage.clear());

test("newest first, first title kept, at most eight", () => {
  rememberChat("t1", "Dubai family trip");
  rememberChat("t2", "GATE revision");
  rememberChat("t1", "a later message");
  expect(recentChats().map((c) => [c.id, c.title])).toEqual([
    ["t1", "Dubai family trip"],
    ["t2", "GATE revision"],
  ]);
  for (let i = 0; i < 10; i++) rememberChat(`x${i}`, `goal ${i}`);
  expect(recentChats()).toHaveLength(8);
});

test("broken storage gives an empty list", () => {
  localStorage.setItem("aim.chat.recent", "{not json");
  expect(recentChats()).toEqual([]);
});
