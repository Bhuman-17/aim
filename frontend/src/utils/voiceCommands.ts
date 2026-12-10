// voiceCommands.ts — The few things said aloud that act directly instead of going to the chat as a
// message: "approve" while a plan preview waits (the same as tapping Approve). Everything else is sent
// to the chat, so a spoken change is still a preview first. Strict on purpose: "approve it but move
// Monday" is a change request, not an approval.
// Called by: pages/ChatPage.tsx.  Tested in: utils/voiceCommands.test.ts.

const APPROVE = /^(?:yes[,!.]?\s*)?(?:please\s+)?(?:approve|approve it|approve the plan|book it|add it to my calendar)(?:\s+please)?[.!]?$/i;

export function isApproval(said: string): boolean {
  return APPROVE.test(said.trim());
}

/** What AIm says when a plan preview arrives (numbers come from the plan itself). */
export function planLine(title: string, steps: number, fits: boolean): string {
  const fit = fits ? "It fits your calendar." : "It doesn't all fit before the deadline yet.";
  return `Here's your plan: ${title}, ${steps} steps. ${fit} Say approve, or tap Approve. You can undo it later.`;
}
