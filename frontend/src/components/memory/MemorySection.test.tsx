// MemorySection.test.tsx — The "You" page lists what AIm remembers; each fact can be edited and forgotten.
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { meApi } from "../../api/pilotApi";
import { renderWithProviders } from "../../test/renderWithProviders";
import type { UserFact } from "../../types/api";
import { MemorySection } from "./MemorySection";

const pune: UserFact = {
  id: "f1",
  key: "home_city",
  value: "Pune",
  category: "home",
  source: "chat",
  updated_at: "2026-12-09T10:00:00Z",
};

beforeEach(() => vi.restoreAllMocks());

test("lists facts and forgets one", async () => {
  vi.spyOn(meApi, "facts").mockResolvedValue([pune]);
  const remove = vi.spyOn(meApi, "deleteFact").mockResolvedValue(undefined);
  renderWithProviders(<MemorySection />);

  expect(await screen.findByText("Pune")).toBeInTheDocument();
  expect(screen.getByText("Home city")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Forget Home city" }));
  await waitFor(() => expect(remove).toHaveBeenCalledWith("f1"));
});

test("edits a fact", async () => {
  vi.spyOn(meApi, "facts").mockResolvedValue([pune]);
  const update = vi.spyOn(meApi, "updateFact").mockResolvedValue({ ...pune, value: "Bangalore", source: "user" });
  renderWithProviders(<MemorySection />);

  fireEvent.click(await screen.findByRole("button", { name: "Edit" }));
  const box = screen.getByLabelText("Home city");
  fireEvent.change(box, { target: { value: "Bangalore" } });
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(update).toHaveBeenCalledWith("f1", "Bangalore"));
});

test("shows an empty state", async () => {
  vi.spyOn(meApi, "facts").mockResolvedValue([]);
  renderWithProviders(<MemorySection />);
  expect(await screen.findByText(/Nothing yet/)).toBeInTheDocument();
});
