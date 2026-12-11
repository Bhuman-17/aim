// ExportDataSection.test.tsx — "Export my data": the ZIP is fetched and saved under a dated name;
// a failure is shown, not hidden.
import { fireEvent, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { ApiError } from "../../api/apiClient";
import { meApi } from "../../api/pilotApi";
import { renderWithProviders } from "../../test/renderWithProviders";
import { ExportDataSection } from "./ExportDataSection";

beforeEach(() => {
  vi.restoreAllMocks();
  URL.createObjectURL = vi.fn(() => "blob:zip");
  URL.revokeObjectURL = vi.fn();
});
afterEach(() => vi.restoreAllMocks());

test("downloads the ZIP with a dated file name", async () => {
  const exportData = vi.spyOn(meApi, "exportData").mockResolvedValue(new Blob(["PK"]));
  const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  renderWithProviders(<ExportDataSection />);

  fireEvent.click(screen.getByRole("button", { name: "Download my data (ZIP)" }));
  expect(await screen.findByText("Downloaded. Check your downloads folder.")).toBeInTheDocument();
  expect(exportData).toHaveBeenCalledOnce();
  const anchor = click.mock.contexts[0] as HTMLAnchorElement;
  expect(anchor.download).toMatch(/^aim-export-\d{4}-\d{2}-\d{2}\.zip$/);
});

test("a server error is shown", async () => {
  vi.spyOn(meApi, "exportData").mockRejectedValue(new ApiError(500, "error", "boom"));
  renderWithProviders(<ExportDataSection />);
  fireEvent.click(screen.getByRole("button", { name: "Download my data (ZIP)" }));
  expect(await screen.findByText(/couldn't be made just now/)).toBeInTheDocument();
});
