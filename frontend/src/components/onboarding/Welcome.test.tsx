// Welcome.test.tsx — The first-run welcome: example goals hand the goal to the Chat, the 3-step tour
// walks Back/Next, Skip remembers, and someone who already has goals never sees it.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { goalsApi } from "../../api/pilotApi";
import { EXAMPLE_GOALS, TOUR, WelcomeGate, welcomedKey } from "./Welcome";

function ChatProbe() {
  const location = useLocation();
  return <p>chat:{(location.state as { message?: string } | null)?.message ?? "none"}</p>;
}

function renderGate() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/"]}>
        <Routes>
          <Route path="/" element={<WelcomeGate userId="u1"><p>the app</p></WelcomeGate>} />
          <Route path="/plans/new" element={<ChatProbe />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("Welcome", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("an example goal opens the Chat with that goal and is remembered", async () => {
    vi.spyOn(goalsApi, "list").mockResolvedValue([]);
    renderGate();
    expect(await screen.findByRole("heading", { name: "What's your AIm?" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: EXAMPLE_GOALS[2] }));
    expect(screen.getByText(`chat:${EXAMPLE_GOALS[2]}`)).toBeInTheDocument();
    expect(localStorage.getItem(welcomedKey("u1"))).toBeTruthy();
  });

  it("the tour walks three steps, Back returns, and Start planning opens the Chat", async () => {
    vi.spyOn(goalsApi, "list").mockResolvedValue([]);
    renderGate();
    fireEvent.click(await screen.findByRole("button", { name: "Show me how it works" }));
    expect(screen.getByRole("heading", { name: TOUR[0].title })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    fireEvent.click(screen.getByRole("button", { name: "Back" }));
    expect(screen.getByRole("heading", { name: TOUR[0].title })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByText(`Step 3 of ${TOUR.length}`)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Start planning" }));
    expect(screen.getByText("chat:none")).toBeInTheDocument();
  });

  it("someone who already has goals goes straight to the app", async () => {
    vi.spyOn(goalsApi, "list").mockResolvedValue([{ id: "g1" } as never]);
    renderGate();
    expect(await screen.findByText("the app")).toBeInTheDocument();
    expect(localStorage.getItem(welcomedKey("u1"))).toBeTruthy();
  });

  it("is shown only once", async () => {
    localStorage.setItem(welcomedKey("u1"), "x");
    const list = vi.spyOn(goalsApi, "list").mockResolvedValue([]);
    renderGate();
    expect(screen.getByText("the app")).toBeInTheDocument();
    expect(list).not.toHaveBeenCalled();
  });
});
