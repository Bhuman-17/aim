// PlanPreviewCard.test.tsx — The heading photo: shows the Unsplash credit while the photo loads, and
// swaps to the drawn illustration (credit hidden) when the photo fails.
// Called by: vitest.  Calls: ./PlanPreviewCard.tsx.  Tested in: this file.
import { fireEvent, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { renderWithProviders } from "../../test/renderWithProviders";
import type { PlanPreview } from "../../types/api";
import { PlanPreviewCard } from "./PlanPreviewCard";

const plan: PlanPreview = {
  title: "Dubai trip",
  domain: "travel",
  plan_shape: "countdown",
  summary: "Get ready for Dubai.",
  steps: [],
  sessions: [],
  fits: true,
  needed_minutes: 60,
  available_minutes: 120,
  leftover_minutes: 60,
  options: [],
  ends_on: "2027-01-10",
  care_area: null,
  care_note: null,
  disclaimer: "",
  flags: [],
  image: {
    url: "https://images.unsplash.com/photo-1",
    alt: "Dubai skyline",
    source: "unsplash",
    credit_name: "A. Photographer",
    credit_url: "https://unsplash.com/@a",
    fallback_url: "/illustrations/travel.svg",
  },
};

test("a photo that fails to load falls back to the illustration and drops the credit", () => {
  renderWithProviders(<PlanPreviewCard plan={plan} onApprove={() => {}} onChange={() => {}} />);
  const img = screen.getByRole("img", { name: "Dubai skyline" });
  expect(img).toHaveAttribute("src", "https://images.unsplash.com/photo-1");
  expect(screen.getByText("A. Photographer")).toBeInTheDocument();

  fireEvent.error(img);
  expect(img).toHaveAttribute("src", "/illustrations/travel.svg");
  expect(screen.queryByText("A. Photographer")).not.toBeInTheDocument();
});
