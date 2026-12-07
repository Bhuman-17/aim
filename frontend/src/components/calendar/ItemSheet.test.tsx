// ItemSheet.test.tsx — The sheet for a tapped calendar item (sessions: done / partly / missed;
// events: delete one-off, or "this one" / "all" for a repeating event), and the ScopeSheet chooser.
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { CalendarItem } from "../../types/api";
import { ItemSheet } from "./ItemSheet";
import { ScopeSheet } from "./ScopeSheet";

const session: CalendarItem = {
  item_type: "work_session",
  id: "s1",
  title: "Read chapter 3",
  starts_at: "2026-12-07T13:30:00Z",
  ends_at: "2026-12-07T14:30:00Z",
  kind: "flexible",
  status: "planned",
  recurring: false,
  is_pinned: false,
};
const college: CalendarItem = { ...session, item_type: "event", id: "e1", title: "College", kind: "fixed", status: null, recurring: true };
const noop = () => {};

describe("ItemSheet", () => {
  it("marks a session done, or asks how many minutes for partly done", () => {
    const onMark = vi.fn();
    render(<ItemSheet item={session} onMark={onMark} onDelete={noop} onClose={noop} />);
    fireEvent.click(screen.getByRole("button", { name: "Done" }));
    expect(onMark).toHaveBeenCalledWith({ status: "done" });
    fireEvent.click(screen.getByRole("button", { name: "Partly" }));
    fireEvent.change(screen.getByLabelText(/How many of the 60 minutes/), { target: { value: "20" } });
    fireEvent.click(screen.getByRole("button", { name: "Save and re-plan the rest" }));
    expect(onMark).toHaveBeenLastCalledWith({ status: "partial", actual_minutes: 20 });
  });

  it("deletes one time or all times of a repeating event", () => {
    const onDelete = vi.fn();
    render(<ItemSheet item={college} onMark={noop} onDelete={onDelete} onClose={noop} />);
    fireEvent.click(screen.getByRole("button", { name: "Delete this one" }));
    expect(onDelete).toHaveBeenCalledWith("this");
    fireEvent.click(screen.getByRole("button", { name: "Delete all" }));
    expect(onDelete).toHaveBeenLastCalledWith("all");
    expect(screen.queryByRole("button", { name: "Done" })).not.toBeInTheDocument();
  });

  it("deletes a one-off event, and Escape closes", () => {
    const onDelete = vi.fn();
    const onClose = vi.fn();
    render(<ItemSheet item={{ ...college, recurring: false }} onMark={noop} onDelete={onDelete} onClose={onClose} />);
    fireEvent.click(screen.getByRole("button", { name: "Delete event" }));
    expect(onDelete).toHaveBeenCalledWith();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(onClose).toHaveBeenCalled();
  });
});

describe("ScopeSheet", () => {
  it("answers this / all, and Escape cancels", () => {
    const onChoose = vi.fn();
    render(<ScopeSheet title="College" onChoose={onChoose} />);
    fireEvent.click(screen.getByRole("button", { name: "Only this one" }));
    expect(onChoose).toHaveBeenCalledWith("this");
    fireEvent.click(screen.getByRole("button", { name: "All of them" }));
    expect(onChoose).toHaveBeenLastCalledWith("all");
    fireEvent.keyDown(window, { key: "Escape" });
    expect(onChoose).toHaveBeenLastCalledWith(null);
  });
});
