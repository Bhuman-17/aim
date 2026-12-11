// voiceCommands.test.ts — Only a clear "approve" approves; anything longer is a change for the chat.
import { expect, test } from "vitest";
import { isApproval, planLine } from "./voiceCommands";

test("only a clear approval approves", () => {
  for (const said of ["Approve.", "yes, approve it", "Book it please", "approve the plan"]) expect(isApproval(said)).toBe(true);
  for (const said of ["approve it but move Monday", "don't approve", "make it cheaper", "approval?"])
    expect(isApproval(said)).toBe(false);
});

test("the spoken plan line uses the plan's own numbers", () => {
  expect(planLine("Run 5 km", 4, true)).toBe(
    "Here's your plan: Run 5 km, 4 steps. It fits your calendar. Say approve, or tap Approve. You can undo it later.",
  );
});
