// autonomy.ts — The three autonomy choices (skills/autonomy.py) in plain words, shared by the
// Settings page and the Goal page so both say exactly the same thing.
// Called by: pages/SettingsPage.tsx, pages/GoalDetailPage.tsx.  Tested in: pages/GoalDetailPage.test.tsx.
import type { Autonomy } from "../types/api";

export const AUTONOMY: { value: Autonomy; label: string; hint: string }[] = [
  { value: "assistant", label: "Assistant", hint: "AIm suggests. Nothing changes until you tap." },
  { value: "copilot", label: "Co-pilot (default)", hint: "AIm prepares each change; one tap to approve." },
  {
    value: "autopilot",
    label: "Autopilot",
    hint: "AIm moves sessions of 30 min or less by itself and tells you, with Undo. Bigger changes still ask.",
  },
];
