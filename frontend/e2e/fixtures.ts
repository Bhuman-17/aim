// fixtures.ts — Sample data shared by e2e specs: one running goal with progress, and a team.
// Called by: e2e/phone-a11y.spec.ts, e2e/screens.spec.ts.  Calls: nothing.  Tested in: those specs.
import type { Goal, GoalProgress, TeamDetail } from "../src/types/api";
import type { ExtraHandler } from "./fakeApi";

export const DEADLINE = new Date(Date.now() + 30 * 24 * 3_600_000).toISOString();
const day = (offset: number) => new Date(Date.now() + offset * 24 * 3_600_000).toISOString().slice(0, 10);

export const GOAL: Goal = {
  id: "g1", space_id: "sp1", goal_type: null, domain: "fitness", plan_shape: "routine",
  title: "Run 5 km without stopping, three easy runs a week", deadline: DEADLINE, priority: "medium",
  importance: "normal", priority_score: 50, status: "planned", created_at: "2026-12-01T00:00:00Z",
};
export const PROGRESS: GoalProgress = {
  goal_id: "g1", title: GOAL.title, domain: "fitness", plan_shape: "routine", deadline: DEADLINE,
  total_minutes: 600, done_minutes: 200, left_minutes: 400, percent: 33, due_minutes: 300, pace: "behind",
  sessions_done: 3, sessions_missed: 1, sessions_left: 5, next_session: new Date(Date.now() + 3_600_000).toISOString(),
  burndown: [
    { day: day(-7), ideal: 600, actual: 600 },
    { day: day(0), ideal: 450, actual: 400 },
    { day: day(23), ideal: 0, actual: null },
  ],
  weeks: [{ week_start: day(-7), planned: 300, actual: 200 }],
  steps: [{ position: 1, title: "Easy walk-run with a very long title that has to wrap", est_minutes: 120, done_minutes: 40, percent: 33 }],
};
export const TEAM: TeamDetail = {
  id: "t1", name: "Running club", my_role: "owner", invitations: [], workload: [
    { user_id: "u2", name: "Bob", steps: 1, estimate_minutes: 120, booked_minutes: 60, done_minutes: 0 },
  ],
  members: [
    { user_id: "u1", name: "E2E Tester", email: "e2e@example.com", role: "owner", is_me: true },
    { user_id: "u2", name: "Bob", email: "bob@example.com", role: "member", is_me: false },
  ],
  goals: [{
    id: "g2", title: "Club relay", deadline: DEADLINE, status: "planned", shared_by: "u2",
    steps: [{ id: "s1", position: 1, title: "Book the track", est_minutes: 120, assignee_id: "u2" }],
  }],
};

/** The fake API answers for a signed-in user with that goal and team. */
export const withGoalAndTeam: ExtraHandler = ({ method, path: p }) => {
  if (method === "GET" && p === "/goals") return { json: [GOAL] };
  if (method === "GET" && p === "/goals/g1") return { json: GOAL };
  if (method === "GET" && p === "/progress") return { json: { goals: [PROGRESS], weeks: PROGRESS.weeks } };
  if (method === "GET" && p === "/teams") return { json: [{ id: "t1", name: TEAM.name, role: "owner", member_count: 2 }] };
  if (method === "GET" && p === "/teams/t1") return { json: TEAM };
  if (method === "GET" && p === "/teams/t1/free-slots") return { json: [] };
  return undefined;
};
