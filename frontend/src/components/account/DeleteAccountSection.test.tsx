// DeleteAccountSection.test.tsx — "Delete my account": nothing is sent until DELETE is typed; after
// deleting, the user is told and signed out; a server error is shown, not hidden.
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { ApiError } from "../../api/apiClient";
import { meApi } from "../../api/pilotApi";
import { setSignOut } from "../../auth/session";
import { renderWithProviders } from "../../test/renderWithProviders";
import { DeleteAccountSection } from "./DeleteAccountSection";

beforeEach(() => vi.restoreAllMocks());

test("nothing is deleted until DELETE is typed; then the user is told and signed out", async () => {
  const remove = vi.spyOn(meApi, "deleteAccount").mockResolvedValue({ teams_deleted: 1, teams_left: 0 });
  const signOut = vi.fn();
  setSignOut(signOut);
  renderWithProviders(<DeleteAccountSection />);

  fireEvent.click(screen.getByRole("button", { name: "Delete my account…" }));
  const confirm = screen.getByRole("button", { name: "Delete my account" });
  const box = screen.getByLabelText("Type DELETE to confirm");
  expect(confirm).toBeDisabled();

  fireEvent.change(box, { target: { value: "delete" } }); // not the exact word
  expect(confirm).toBeDisabled();
  fireEvent.submit(box.closest("form") as HTMLFormElement); // Enter does nothing either
  expect(remove).not.toHaveBeenCalled();

  fireEvent.change(box, { target: { value: "DELETE" } });
  fireEvent.click(confirm);
  expect(await screen.findByText("Your account is deleted")).toBeInTheDocument();
  expect(remove).toHaveBeenCalledWith("DELETE");

  fireEvent.click(screen.getByRole("button", { name: "Close" }));
  expect(signOut).toHaveBeenCalled();
});

test("cancel closes the form; an error from the server is shown", async () => {
  vi.spyOn(meApi, "deleteAccount").mockRejectedValue(new ApiError(403, "forbidden", "You need to be signed in."));
  renderWithProviders(<DeleteAccountSection />);

  fireEvent.click(screen.getByRole("button", { name: "Delete my account…" }));
  fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
  expect(screen.queryByLabelText("Type DELETE to confirm")).toBeNull();

  fireEvent.click(screen.getByRole("button", { name: "Delete my account…" }));
  fireEvent.change(screen.getByLabelText("Type DELETE to confirm"), { target: { value: "DELETE" } });
  fireEvent.click(screen.getByRole("button", { name: "Delete my account" }));
  await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("You need to be signed in."));
});
