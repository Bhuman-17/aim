// FeedbackButtons.test.tsx — 👍 sends only the rating; 👎 asks first, says what is shared, then sends
// the excerpt and the note; Cancel sends nothing.
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { feedbackApi } from "../../api/pilotApi";
import { renderWithProviders } from "../../test/renderWithProviders";
import { FeedbackButtons } from "./FeedbackButtons";

beforeEach(() => vi.restoreAllMocks());

test("thumbs up sends just the rating", async () => {
  const send = vi.spyOn(feedbackApi, "send").mockResolvedValue({ id: "f1", rating: "up" });
  renderWithProviders(<FeedbackButtons kind="plan" excerpt="Trip plan" />);
  fireEvent.click(screen.getByRole("button", { name: "Helpful" }));
  await waitFor(() => expect(send).toHaveBeenCalledWith({ kind: "plan", rating: "up" }));
  expect(await screen.findByText("Thanks for the feedback.")).toBeInTheDocument();
});

test("thumbs down says what is shared and sends nothing until Send", async () => {
  const send = vi.spyOn(feedbackApi, "send").mockResolvedValue({ id: "f2", rating: "down" });
  renderWithProviders(<FeedbackButtons kind="answer" excerpt={"Me: hi\nAIm: hello"} />);
  fireEvent.click(screen.getByRole("button", { name: "Not helpful" }));
  expect(screen.getByText("Sending shares your message and AIm's reply with AIm's reviewers so they can fix it.")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
  expect(send).not.toHaveBeenCalled();

  fireEvent.click(screen.getByRole("button", { name: "Not helpful" }));
  fireEvent.change(screen.getByLabelText("What was wrong? (optional)"), { target: { value: "  wrong page  " } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  await waitFor(() =>
    expect(send).toHaveBeenCalledWith({ kind: "answer", rating: "down", excerpt: "Me: hi\nAIm: hello", note: "wrong page" }),
  );
});
