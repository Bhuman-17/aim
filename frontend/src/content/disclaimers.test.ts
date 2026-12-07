// disclaimers.test.ts — The frontend copy must match docs/DISCLAIMERS.md word for word.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { expect, test } from "vitest";
import { CARE_NOTES, CONSENT_BODY, CONSENT_BUTTON, CONSENT_TITLE, PLAN_PREVIEW_LINE } from "./disclaimers";

const normalise = (text: string) =>
  text
    .replace(/\*\*/g, "")
    .replace(/^\s*-\s+\w+:\s*/gm, "")
    .split(/\s+/)
    .join(" ");

const doc = normalise(readFileSync(resolve(__dirname, "../../../docs/DISCLAIMERS.md"), "utf-8"));

test("every disclaimer text appears in docs/DISCLAIMERS.md", () => {
  for (const text of [CONSENT_TITLE, ...CONSENT_BODY, CONSENT_BUTTON, PLAN_PREVIEW_LINE, ...Object.values(CARE_NOTES)]) {
    expect(doc).toContain(normalise(text));
  }
});
