// QuestionCard.test.tsx — "I assumed these" chips (edited → assumed_<key>) and the optional extras offer.
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import type { Question } from "../../types/api";
import { QuestionCard } from "./QuestionCard";

const PACE: Question = { id: "q1_x_pace", text: "What pace?", kind: "choice", options: [{ label: "Relaxed", value: "Relaxed" }, { label: "Packed", value: "Packed" }], allow_free_text: true };
const FOOD: Question = { id: "q1_x_food", text: "Food?", kind: "choice", options: [{ label: "Veg", value: "Veg" }, { label: "Anything", value: "Anything" }], allow_free_text: true };

test("I assumed chips can be changed and are sent as assumed_<key>", () => {
  const onSubmit = vi.fn();
  render(
    <QuestionCard
      questions={[PACE]}
      onSubmit={onSubmit}
      assumed={[{ key: "origin", label: "Starting from", value: "Pune", source: "memory" }]}
    />,
  );
  expect(screen.getByText("I assumed these. Tap to change:")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Starting from: Pune. Change" }));
  fireEvent.change(screen.getByLabelText("Starting from"), { target: { value: "Mumbai" } });
  fireEvent.keyDown(screen.getByLabelText("Starting from"), { key: "Enter" });
  fireEvent.click(screen.getByRole("button", { name: "Relaxed" }));
  fireEvent.click(screen.getByRole("button", { name: "Build my plan" }));
  expect(onSubmit).toHaveBeenCalledWith({ q1_x_pace: "Relaxed", assumed_origin: "Mumbai" });
});

test("the optional extras are an offer first: Skip sends nothing, Answer opens them and any subset is fine", () => {
  const onSubmit = vi.fn();
  const { unmount } = render(<QuestionCard questions={[PACE, FOOD]} onSubmit={onSubmit} optional />);
  expect(screen.getByText("Want it more tailored? 2 quick extras: what pace, food.")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Skip, it's fine" }));
  expect(onSubmit).toHaveBeenLastCalledWith({});
  unmount();

  render(<QuestionCard questions={[PACE, FOOD]} onSubmit={onSubmit} optional />);
  fireEvent.click(screen.getByRole("button", { name: "Answer 2 more" }));
  fireEvent.click(screen.getByRole("button", { name: "Veg" }));
  fireEvent.click(screen.getByRole("button", { name: "Use these answers" }));
  expect(onSubmit).toHaveBeenLastCalledWith({ q1_x_food: "Veg" });
});
