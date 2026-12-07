// ReplanCard.test.tsx — The re-plan card: proposed vs applied, "order kept" vs relaxed order (rule 3c),
// leftover minutes, and the buttons it offers in each state.
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { PlanChange, PlanChangeItem } from "../../types/api";
import { ReplanCard } from "./ReplanCard";

const item: PlanChangeItem = {
  session_id: "s1",
  title: "Read chapter 3",
  action: "move",
  before: { starts_at: "2026-12-07T06:30:00Z", ends_at: "2026-12-07T07:30:00Z" },
  kept: null,
  new: [{ starts_at: "2026-12-07T10:00:00Z", ends_at: "2026-12-07T11:00:00Z" }],
  minutes_done: 0,
  unplaced_minutes: 0,
};

const change = (over: Partial<PlanChange> = {}): PlanChange => ({
  id: "c1",
  status: "proposed",
  reason: "“Busy (30 min)” clashed with your plan",
  items: [item],
  fits: true,
  leftover_minutes: 0,
  ...over,
});

const noop = () => {};

describe("ReplanCard", () => {
  it("proposes the move and says the order is kept", () => {
    const onApprove = vi.fn();
    render(<ReplanCard change={change()} onApprove={onApprove} onReject={noop} onUndo={noop} onClose={noop} />);
    expect(screen.getByRole("heading", { name: "1 session to move" })).toBeInTheDocument();
    expect(screen.getByText("Order kept · still on track.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Move them" }));
    expect(onApprove).toHaveBeenCalled();
  });

  it("says so honestly when a piece now comes after the next step starts", () => {
    const relaxed = change({ items: [{ ...item, order_relaxed: true }] });
    render(<ReplanCard change={relaxed} onApprove={noop} onReject={noop} onUndo={noop} onClose={noop} />);
    expect(screen.getByText(/after the next step has started/)).toBeInTheDocument();
    expect(screen.getByText(/one piece now comes a little after the next step starts/)).toBeInTheDocument();
    expect(screen.queryByText("Order kept · still on track.")).not.toBeInTheDocument();
  });

  it("reports leftover minutes and offers Undo once applied", () => {
    const onUndo = vi.fn();
    const applied = change({
      status: "applied",
      fits: false,
      leftover_minutes: 20,
      items: [{ ...item, unplaced_minutes: 20 }],
    });
    render(<ReplanCard change={applied} onApprove={noop} onReject={noop} onUndo={onUndo} onClose={noop} />);
    expect(screen.getByText(/20 min don't fit before the deadline/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Move them" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Undo" }));
    expect(onUndo).toHaveBeenCalled();
  });
});
