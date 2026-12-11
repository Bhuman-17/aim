// AreaNamesSection.test.tsx — Renaming an area saves only the non-blank, trimmed names.
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { meApi } from "../../api/pilotApi";
import { renderWithProviders } from "../../test/renderWithProviders";
import type { Preferences } from "../../types/api";
import { AreaNamesSection } from "./AreaNamesSection";

test("saves trimmed names and drops blank ones", async () => {
  const prefs = { area_names: { family: "Home" } } as unknown as Preferences;
  const update = vi.spyOn(meApi, "updatePreferences").mockResolvedValue(prefs);
  renderWithProviders(<AreaNamesSection prefs={prefs} />);
  fireEvent.change(screen.getByLabelText("Name for Office"), { target: { value: "  Day job " } });
  fireEvent.change(screen.getByLabelText("Name for Family"), { target: { value: " " } });
  fireEvent.click(screen.getByRole("button", { name: "Save names" }));
  await waitFor(() => expect(update).toHaveBeenCalledWith({ area_names: { office: "Day job" } }));
  expect(await screen.findByText("Saved.")).toBeInTheDocument();
});
