// disclaimers.ts — The exact texts AIm shows (consent, plan line, care notes). Called by: ConsentScreen, PlanPreviewCard.
// Change wording ONLY in docs/DISCLAIMERS.md, then here (and backend/app/core/disclaimers.py).
// Tested in: disclaimers.test.ts (every text must appear word for word in docs/DISCLAIMERS.md).

export const CONSENT_TITLE = "AIm helps you plan. You decide what to do.";

export const CONSENT_BODY = [
  "Plans are made with AI and can contain mistakes or miss things. They're a starting point to guide you, not instructions you must follow. You're responsible for what you choose to do. For health, money or legal matters, check with a qualified professional.",
  "AIm won't help plan anything that could hurt you or other people.",
];

export const CONSENT_BUTTON = "I understand";

export const PLAN_PREVIEW_LINE = "AI-generated plan · may contain mistakes · you're in control of what you follow.";

export const CARE_NOTES: Record<"health" | "money" | "legal", string> = {
  health:
    "This is a general routine, not medical advice. If you have a health condition, are pregnant or take medicine, check with a doctor before starting.",
  money: "This is budgeting help, not financial advice.",
  legal: "This organises your steps. It isn't legal advice; a lawyer can tell you what applies to your case.",
};
