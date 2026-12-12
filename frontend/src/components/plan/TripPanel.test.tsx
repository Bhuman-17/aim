// TripPanel.test.tsx — A trip's Day by day weather, the stops listed beside the map, the OpenStreetMap
// credit, the money line with its rate date, and the plain notes when a part couldn't be found.
// The Leaflet map itself is mocked (jsdom can't draw it); e2e/trip.spec.ts checks it in a browser.
import { screen } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { goalsApi } from "../../api/pilotApi";
import { renderWithProviders } from "../../test/renderWithProviders";
import type { Trip } from "../../types/api";
import { rateText, TripPanel, weatherText } from "./TripPanel";

vi.mock("./TripMap", () => ({
  default: ({ pins, place }: { pins: unknown[]; place: string }) => (
    <div data-testid="trip-map">{`map of ${place} with ${pins.length} pins`}</div>
  ),
}));

const TRIP: Trip = {
  place: "Dubai",
  found: true,
  lat: 25.07,
  lon: 55.18,
  pins: [
    { n: 1, title: "Day 1: Arrive · Dubai Marina evening walk", place: "Dubai Marina", lat: 25.08, lon: 55.14 },
    { n: 2, title: "Day 2: Burj Khalifa at sunset", place: "Burj Khalifa", lat: 25.19, lon: 55.27 },
  ],
  days: [
    { position: 2, title: "Day 1: Arrive · Dubai Marina evening walk", date: "2026-12-25", weather: { max: 26, min: 19, rain: 0 } },
    { position: 3, title: "Day 2: Burj Khalifa at sunset", date: "2027-01-20", weather: null },
  ],
  forecast_note: "The forecast appears about 16 days before each day.",
  money: { code: "AED", inr_per_unit: 25.196, date: "2026-12-11", budget_inr: 300000, budget_local: 11907 },
};

beforeEach(() => vi.restoreAllMocks());

test("shows weather per day, the stops, the map credit and the budget in local money", async () => {
  vi.spyOn(goalsApi, "trip").mockResolvedValue(TRIP);
  renderWithProviders(<TripPanel goalId="g1" />);
  expect(await screen.findByRole("heading", { name: "Day by day" })).toBeInTheDocument();
  expect(screen.getAllByTestId("trip-day")).toHaveLength(2);
  expect(screen.getByText("26° / 19° · 0% rain")).toBeInTheDocument();
  expect(screen.getByText("No forecast yet")).toBeInTheDocument();
  expect(screen.getByText(TRIP.forecast_note!)).toBeInTheDocument();
  expect(await screen.findByText("map of Dubai with 2 pins")).toBeInTheDocument();
  expect(screen.getByText("On the map: Burj Khalifa")).toBeInTheDocument(); // the pins as text
  expect(screen.getAllByTestId("trip-day")[1]).toHaveTextContent(/^Day 2.*Burj Khalifa at sunset/);
  expect(screen.getByRole("link", { name: "OpenStreetMap contributors" })).toHaveAttribute(
    "href",
    "https://www.openstreetmap.org/copyright",
  );
  expect(screen.getByText("₹3,00,000")).toBeInTheDocument();
  expect(screen.getByText(/≈ AED 11,907/)).toBeInTheDocument();
  expect(screen.getByText(/^1 AED = ₹25\.2 · /)).toBeInTheDocument();
});

test("says so when the place isn't on the map and hides money without a rate", async () => {
  vi.spyOn(goalsApi, "trip").mockResolvedValue({
    ...TRIP, place: "Atlantisss", found: false, lat: null, lon: null, pins: [], days: [], forecast_note: null, money: null,
  });
  renderWithProviders(<TripPanel goalId="g1" />);
  expect(await screen.findByText("Couldn't find Atlantisss on the map.")).toBeInTheDocument();
  expect(screen.queryByTestId("trip-map")).not.toBeInTheDocument();
  expect(screen.queryByRole("heading", { name: "Money" })).not.toBeInTheDocument();
  expect(screen.queryByRole("heading", { name: "Day by day" })).not.toBeInTheDocument();
});

test("asks for a budget when there is none, and shows nothing for a plan that isn't a trip", async () => {
  vi.spyOn(goalsApi, "trip").mockResolvedValue({ ...TRIP, money: { ...TRIP.money!, budget_inr: null, budget_local: null } });
  const { unmount } = renderWithProviders(<TripPanel goalId="g1" />);
  expect(await screen.findByText("Add a budget to see it in AED.")).toBeInTheDocument();
  unmount();
  vi.spyOn(goalsApi, "trip").mockResolvedValue(null);
  const { container } = renderWithProviders(<TripPanel goalId="g2" />);
  await vi.waitFor(() => expect(container).toBeEmptyDOMElement());
});

test("text helpers", () => {
  expect(rateText({ code: "THB", inr_per_unit: 2.4567, date: "2026-12-11", budget_inr: null, budget_local: null })).toMatch(
    /^1 THB = ₹2\.46 · /,
  );
  expect(weatherText({ position: 1, title: "x", date: null, weather: { max: 30, min: 22, rain: null } })).toBe("30° / 22°");
  expect(weatherText({ position: 1, title: "x", date: null, weather: null })).toBeNull();
});
