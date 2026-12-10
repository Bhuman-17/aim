// TeamPage.test.tsx — Teams-lite screens with a mocked API: roles decide what you can change, invites
// show "sent" or a copy link, assigning a step reports moved/overlapping sessions, common free slots,
// the workload table, unshare / delete team (owner only), leaving, creating a team, and joining only on an
// explicit tap.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, expect, test, vi } from "vitest";
import { goalsApi } from "../api/pilotApi";
import { teamsApi } from "../api/teamsApi";
import type { Goal, TeamDetail, TeamRole } from "../types/api";
import { JoinTeamPage } from "./JoinTeamPage";
import { TeamPage } from "./TeamPage";
import { TeamsPage } from "./TeamsPage";

const ME = "u-me";
const BOB = "u-bob";

function team(myRole: TeamRole): TeamDetail {
  return {
    id: "t1",
    name: "Launch crew",
    my_role: myRole,
    members: [
      { user_id: ME, name: "Asha", email: "asha@example.com", role: myRole, is_me: true },
      { user_id: BOB, name: "Bob", email: "bob@example.com", role: myRole === "owner" ? "member" : "owner", is_me: false },
    ],
    invitations: myRole === "owner" ? [{ id: "i1", email: "carol@example.com", role: "viewer", expires_at: "2026-12-11T00:00:00Z" }] : [],
    goals: [
      {
        id: "g1",
        title: "Ship v1",
        deadline: "2026-12-20T00:00:00Z",
        status: "planned",
        shared_by: BOB,
        steps: [
          { id: "s1", position: 1, title: "Release notes", est_minutes: 120, assignee_id: null },
          { id: "s2", position: 2, title: "Demo video", est_minutes: 90, assignee_id: BOB },
        ],
      },
    ],
    workload: [
      { user_id: BOB, name: "Bob", steps: 1, estimate_minutes: 90, booked_minutes: 60, done_minutes: 30 },
      { user_id: null, name: "Not assigned", steps: 1, estimate_minutes: 120, booked_minutes: 0, done_minutes: 0 },
    ],
  };
}

const myGoal: Goal = {
  id: "g9",
  space_id: "personal",
  goal_type: null,
  domain: "career",
  plan_shape: "effort",
  title: "Portfolio site",
  deadline: "2026-12-30T00:00:00Z",
  priority: "medium",
  importance: "normal",
  priority_score: 50,
  status: "planned",
  created_at: "2026-12-01T00:00:00Z",
};

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <Routes>
          <Route path="/teams" element={<TeamsPage />} />
          <Route path="/teams/:teamId" element={<TeamPage />} />
          <Route path="/join/:token" element={<JoinTeamPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.restoreAllMocks();
  vi.spyOn(teamsApi, "list").mockResolvedValue([{ id: "t1", name: "Launch crew", role: "owner", member_count: 2 }]);
  vi.spyOn(teamsApi, "freeSlots").mockResolvedValue([
    { starts_at: "2026-12-05T04:30:00Z", ends_at: "2026-12-05T06:30:00Z", minutes: 120 },
  ]);
  vi.spyOn(goalsApi, "list").mockResolvedValue([myGoal]);
});

test("an owner manages roles, invites (with a copy link when email fails) and shares a goal", async () => {
  vi.spyOn(teamsApi, "get").mockResolvedValue(team("owner"));
  const invite = vi
    .spyOn(teamsApi, "invite")
    .mockResolvedValue({ id: "i2", email: "dev@example.com", role: "member", expires_at: "", sent: false, link: "http://x/join/abc" });
  const share = vi.spyOn(teamsApi, "shareGoal").mockResolvedValue(team("owner").goals[0]);
  renderAt("/teams/t1");

  expect(await screen.findByRole("heading", { name: "Launch crew" })).toBeInTheDocument();
  expect(screen.getByRole("combobox", { name: "Role of Bob" })).toHaveValue("member");
  expect(screen.getByText("carol@example.com · Viewer")).toBeInTheDocument();

  fireEvent.change(screen.getByLabelText("Email to invite"), { target: { value: "dev@example.com" } });
  fireEvent.click(screen.getByRole("button", { name: "Invite" }));
  expect(await screen.findByLabelText("Invite link")).toHaveValue("http://x/join/abc");
  expect(invite).toHaveBeenCalledWith("t1", "dev@example.com", "member");

  fireEvent.change(await screen.findByLabelText("Goal to share"), { target: { value: "g9" } });
  fireEvent.click(screen.getByRole("button", { name: "Share with team" }));
  await waitFor(() => expect(share).toHaveBeenCalledWith("t1", "g9"));
}, 15_000); // many steps in one test; slow on a busy machine

test("assigning a step says how many sessions moved and overlap busy time", async () => {
  vi.spyOn(teamsApi, "get").mockResolvedValue(team("owner"));
  const assign = vi
    .spyOn(teamsApi, "assignStep")
    .mockResolvedValue({ step_id: "s1", assignee_id: BOB, moved_sessions: 2, clashing_sessions: 1 });
  renderAt("/teams/t1");
  fireEvent.change(await screen.findByRole("combobox", { name: "Who does Release notes" }), { target: { value: BOB } });
  expect(await screen.findByText(/is now Bob's\. 2 sessions moved to Bob's calendar\. 1 overlaps busy time/)).toBeInTheDocument();
  expect(assign).toHaveBeenCalledWith("t1", "s1", BOB);
});

test("a member can only take a free step for themself; a viewer changes nothing", async () => {
  vi.spyOn(teamsApi, "get").mockResolvedValue(team("member"));
  const { unmount } = renderAt("/teams/t1");
  const free = await screen.findByRole("combobox", { name: "Who does Release notes" });
  expect(within(free).getAllByRole("option").map((o) => o.textContent)).toEqual(["Not assigned", "Me"]);
  expect(screen.queryByRole("combobox", { name: "Who does Demo video" })).toBeNull(); // Bob's step
  expect(screen.queryByLabelText("Email to invite")).toBeNull();
  expect(screen.getByRole("button", { name: "Leave team" })).toBeInTheDocument();
  unmount();

  vi.spyOn(teamsApi, "get").mockResolvedValue(team("viewer"));
  renderAt("/teams/t1");
  await screen.findByRole("heading", { name: "Launch crew" });
  expect(screen.queryAllByRole("combobox")).toHaveLength(0);
  expect(screen.queryByLabelText("Goal to share")).toBeNull();
});

test("common free slots and the workload table", async () => {
  vi.spyOn(teamsApi, "get").mockResolvedValue(team("owner"));
  renderAt("/teams/t1");
  const slots = await screen.findByRole("region", { name: "When is everyone free?" });
  await waitFor(() => expect(within(slots).getAllByText(/–/)).toHaveLength(1));
  fireEvent.click(within(slots).getByRole("radio", { name: "2 h" }));
  await waitFor(() => expect(teamsApi.freeSlots).toHaveBeenLastCalledWith("t1", expect.any(Date), expect.any(Date), 120));

  const workload = screen.getByRole("region", { name: "Workload" });
  expect(within(workload).getByRole("cell", { name: "1 h 30 min" })).toBeInTheDocument();
  expect(within(workload).getByRole("cell", { name: "Not assigned" })).toBeInTheDocument();
});

test("creating a team opens it", async () => {
  vi.spyOn(teamsApi, "get").mockResolvedValue(team("owner"));
  const create = vi.spyOn(teamsApi, "create").mockResolvedValue({ id: "t1", name: "Launch crew", role: "owner", member_count: 1 });
  renderAt("/teams");
  expect(await screen.findByRole("link", { name: /Launch crew/ })).toHaveAttribute("href", "/teams/t1");
  fireEvent.change(screen.getByLabelText("Team name"), { target: { value: "Launch crew" } });
  fireEvent.click(screen.getByRole("button", { name: "Create team" }));
  expect(await screen.findByRole("heading", { name: "Launch crew" })).toBeInTheDocument();
  expect(create).toHaveBeenCalledWith("Launch crew");
});

test("joining happens only on the button, and errors are shown", async () => {
  const accept = vi.spyOn(teamsApi, "accept").mockRejectedValueOnce(new Error("This invite is for a different email."));
  renderAt("/join/tok123");
  expect(accept).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Join team" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("different email");
  expect(accept).toHaveBeenCalledWith("tok123");
});

test("the owner can unshare any goal and delete the team; deleting goes back to the team list", async () => {
  vi.spyOn(teamsApi, "get").mockResolvedValue(team("owner"));
  const unshare = vi.spyOn(teamsApi, "unshareGoal").mockResolvedValue({ goal_id: "g1", moved_sessions: 0 });
  const remove = vi.spyOn(teamsApi, "remove").mockResolvedValue({ team_id: "t1", moved_sessions: 1 });
  renderAt("/teams/t1");

  fireEvent.click(await screen.findByRole("button", { name: "Unshare Ship v1" }));
  expect(unshare).not.toHaveBeenCalled(); // first tap only asks
  fireEvent.click(screen.getByRole("button", { name: "Unshare" }));
  expect(await screen.findByText(/"Ship v1" is no longer shared\. It keeps its steps and calendar sessions\./)).toBeInTheDocument();
  expect(unshare).toHaveBeenCalledWith("t1", "g1");

  fireEvent.click(screen.getByRole("button", { name: "Delete team…" }));
  expect(remove).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Yes, delete “Launch crew”" }));
  await waitFor(() => expect(remove).toHaveBeenCalledWith("t1"));
  expect(await screen.findByRole("heading", { name: "Teams" })).toBeInTheDocument();
});

test("the person who shared a goal can unshare it, whatever their role", async () => {
  const mine = team("member");
  mine.goals = [{ ...mine.goals[0], shared_by: ME }];
  vi.spyOn(teamsApi, "get").mockResolvedValue(mine);
  const unshare = vi.spyOn(teamsApi, "unshareGoal").mockResolvedValue({ goal_id: "g1", moved_sessions: 0 });
  renderAt("/teams/t1");

  fireEvent.click(await screen.findByRole("button", { name: "Unshare Ship v1" }));
  fireEvent.click(screen.getByRole("button", { name: "Unshare" }));
  await waitFor(() => expect(unshare).toHaveBeenCalledWith("t1", "g1"));
  expect(screen.queryByRole("button", { name: /Delete team/ })).toBeNull(); // still not the owner
});

test("members and viewers see no unshare (on goals others shared) or delete; leaving goes back to the team list", async () => {
  for (const role of ["member", "viewer", "lead"] as const) {
    vi.spyOn(teamsApi, "get").mockResolvedValue(team(role));
    const { unmount } = renderAt("/teams/t1");
    await screen.findByRole("heading", { name: "Launch crew" });
    expect(screen.queryByRole("button", { name: /Unshare/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /Delete team/ })).toBeNull();
    unmount();
  }

  vi.spyOn(teamsApi, "get").mockResolvedValue(team("member"));
  const leave = vi.spyOn(teamsApi, "removeMember").mockResolvedValue(undefined);
  renderAt("/teams/t1");
  fireEvent.click(await screen.findByRole("button", { name: "Leave team" }));
  fireEvent.click(screen.getByRole("button", { name: "Leave" }));
  await waitFor(() => expect(leave).toHaveBeenCalledWith("t1", ME));
  expect(await screen.findByRole("heading", { name: "Teams" })).toBeInTheDocument();
});
