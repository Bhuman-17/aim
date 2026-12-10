// ReminderSettings.test.tsx — The Reminders card edits the page's draft: minutes, quiet hours on/off
// (both ends or neither), and the opt-in briefing with its hour.
import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { expect, test } from "vitest";
import type { Preferences } from "../../types/api";
import { ReminderSettings } from "./ReminderSettings";

const PREFS: Preferences = {
  day_start: "06:30:00",
  day_end: "23:00:00",
  work_weekdays: [0, 1, 2, 3, 4, 5, 6],
  focus_level: "medium",
  max_sessions_per_day: 2,
  approval_mode: "ask",
  autonomy: "copilot",
  reminders_on: true,
  reminder_minutes: 15,
  deadline_days: 3,
  at_risk_alerts: true,
  quiet_start: null,
  quiet_end: null,
  briefing_email: false,
  briefing_hour: 7,
};

let latest: Preferences = PREFS;

function Harness() {
  const [draft, setDraft] = useState(PREFS);
  latest = draft;
  return <ReminderSettings draft={draft} set={(c) => setDraft({ ...draft, ...c })} />;
}

test("edits reminders, quiet hours and the opt-in briefing", () => {
  render(<Harness />);
  expect(screen.getByRole("heading", { name: "Reminders" })).toBeInTheDocument();

  fireEvent.change(screen.getByLabelText("Minutes before a session"), { target: { value: "30" } });
  expect(latest.reminder_minutes).toBe(30);

  expect(screen.queryByLabelText("Quiet hours start")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("checkbox", { name: /Quiet hours/ }));
  expect([latest.quiet_start, latest.quiet_end]).toEqual(["22:00", "07:00"]);
  fireEvent.change(screen.getByLabelText("Quiet hours start"), { target: { value: "21:30" } });
  expect(latest.quiet_start).toBe("21:30");
  fireEvent.click(screen.getByRole("checkbox", { name: /Quiet hours/ }));
  expect([latest.quiet_start, latest.quiet_end]).toEqual([null, null]);

  expect(screen.queryByLabelText("Briefing hour")).not.toBeInTheDocument(); // off by default
  fireEvent.click(screen.getByRole("checkbox", { name: /Daily briefing email/ }));
  fireEvent.change(screen.getByLabelText("Briefing hour"), { target: { value: "6" } });
  expect([latest.briefing_email, latest.briefing_hour]).toEqual([true, 6]);

  fireEvent.click(screen.getByRole("checkbox", { name: /Before each session/ }));
  expect(latest.reminders_on).toBe(false);
  expect(screen.queryByLabelText("Minutes before a session")).not.toBeInTheDocument();
});
