// chatApi.test.ts — The SSE parser: whole events, events split across chunks, bad JSON.
import { expect, test } from "vitest";
import { parseSseBlocks } from "./chatApi";

test("parses complete events and keeps the unfinished rest", () => {
  const { events, rest } = parseSseBlocks(
    'event: status\ndata: {"step": "Checking"}\n\nevent: message\ndata: {"text": "Hi"}\n\nevent: done\ndata: {"thr',
  );
  expect(events).toEqual([
    { event: "status", data: { step: "Checking" } },
    { event: "message", data: { text: "Hi" } },
  ]);
  expect(rest).toBe('event: done\ndata: {"thr');
});

test("handles Windows line endings and bad JSON", () => {
  const { events } = parseSseBlocks('event: plan\r\ndata: {oops\r\n\r\n');
  expect(events).toEqual([{ event: "error", data: { message: "The reply could not be read." } }]);
});
