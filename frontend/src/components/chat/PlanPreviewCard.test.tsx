// PlanPreviewCard.test.tsx — The heading photo: shows the Unsplash credit while the photo loads, and
// swaps to the drawn illustration (credit hidden) when the photo fails.
// Called by: vitest.  Calls: ./PlanPreviewCard.tsx.  Tested in: this file.
import { fireEvent, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { renderWithProviders } from "../../test/renderWithProviders";
import type { PlanPreview } from "../../types/api";
import { formatDay } from "../../utils/time";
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

test("photos say 'Photo by … on Unsplash' with both links; a day card shows its own photo", () => {
  const day = {
    position: 1,
    title: "Day 1: Old Dubai and the souks",
    description: "Walk the creek.",
    est_minutes: 240,
    optional: false,
    source_ref: null,
    latest_by: null,
    image: { url: "https://images.unsplash.com/day-1", alt: "Spice souk", source: "unsplash", credit_name: "B. Shooter", credit_url: "https://unsplash.com/@b" },
  };
  renderWithProviders(<PlanPreviewCard plan={{ ...plan, steps: [day] }} onApprove={() => {}} onChange={() => {}} />);
  expect(screen.getByRole("link", { name: "A. Photographer" })).toHaveAttribute("href", "https://unsplash.com/@a");
  const unsplash = screen.getAllByRole("link", { name: "Unsplash" });
  expect(unsplash[0].getAttribute("href")).toContain("utm_source=aim");
  expect(screen.getByRole("img", { name: "Spice souk" })).toHaveAttribute("src", "https://images.unsplash.com/day-1");
  expect(screen.getByRole("link", { name: "B. Shooter" })).toBeInTheDocument();
});

test("while the plan is checked, Approve waits; the checked plan says when it was improved (decision 3)", () => {
  const first = renderWithProviders(<PlanPreviewCard plan={{ ...plan, checking: true }} onApprove={() => {}} onChange={() => {}} />);
  expect(screen.getByRole("status")).toHaveTextContent("Checking sources and safety");
  expect(screen.getByRole("button", { name: "Approve and add to calendar" })).toBeDisabled();
  first.unmount();
  renderWithProviders(<PlanPreviewCard plan={{ ...plan, checking: false, improved: true }} onApprove={() => {}} onChange={() => {}} />);
  expect(screen.queryByRole("status")).toBeNull();
  expect(screen.getByText(/Improved/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Approve and add to calendar" })).toBeEnabled();
});

test("a trip's days show on their real dates, apart from the prep sessions (day run item 6)", () => {
  const trip: PlanPreview = {
    ...plan,
    plan_shape: "itinerary",
    trip_days: [
      { step_position: 2, title: "Day 1: arrive, Dubai Marina", day: "2026-12-25" },
      { step_position: 3, title: "Day 2: Old Dubai", day: "2026-12-26" },
    ],
  };
  renderWithProviders(<PlanPreviewCard plan={trip} onApprove={() => {}} onChange={() => {}} />);
  const days = screen.getByRole("region", { name: "Your trip days" });
  expect(days).toHaveTextContent("Day 1: arrive, Dubai Marina");
  expect(days).toHaveTextContent(formatDay("2026-12-25T12:00:00"));
  expect(days).toHaveTextContent(formatDay("2026-12-26T12:00:00"));
});

test("a plan of events shows no hours of work; a trip day is a whole day, a booking is minutes", () => {
  const step = { description: "", optional: false, latest_by: null, source_ref: null };
  const steps = [
    { ...step, position: 1, title: "Book the hotel", est_minutes: 15 },
    { ...step, position: 2, title: "Day 1: Arrive", est_minutes: 180 },
  ] as unknown as PlanPreview["steps"];
  const trip = { ...plan, needed_minutes: 0, steps, trip_days: [{ step_position: 2, title: "Day 1: Arrive", day: "2026-12-22" }] };
  renderWithProviders(<PlanPreviewCard plan={trip as PlanPreview} onApprove={() => {}} onChange={() => {}} />);
  expect(screen.queryByRole("region", { name: "Time needed" })).not.toBeInTheDocument();
  expect(screen.getByText("15 min")).toBeInTheDocument();
  expect(screen.getByText("Whole day")).toBeInTheDocument();
});
