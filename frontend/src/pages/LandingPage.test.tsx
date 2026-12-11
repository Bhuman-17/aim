// LandingPage.test.tsx — The signed-out landing page links to the four legal pages in its footer, and
// "Sign in" calls onSignIn.
import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { LEGAL_DOCS } from "../content/legal";
import { LandingPage } from "./LandingPage";

test("the footer links every legal page and Sign in works", () => {
  const onSignIn = vi.fn();
  render(<LandingPage onSignIn={onSignIn} />);
  const legal = within(screen.getByRole("navigation", { name: "Legal" }));
  for (const doc of LEGAL_DOCS) expect(legal.getByRole("link", { name: doc.title })).toHaveAttribute("href", `/legal/${doc.slug}`);
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(onSignIn).toHaveBeenCalledOnce();
});

test("the life areas section names all six areas and the balance line", () => {
  render(<LandingPage onSignIn={() => {}} />);
  const areas = within(screen.getByRole("region", { name: "One buddy for every side of your life" }));
  for (const name of ["Office", "Learning", "Travel", "Fitness", "Family", "Personal"]) expect(areas.getByText(name)).toBeInTheDocument();
  expect(areas.getByText("Work, study, fitness, travel: one buddy plans it all, and balances it for you.")).toBeInTheDocument();
});
