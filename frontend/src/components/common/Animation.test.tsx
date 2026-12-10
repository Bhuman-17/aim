// Animation.test.tsx — The three Lottie files are valid; the plane and runner play, or stand still
// with "reduce motion"; confetti never appears with "reduce motion" and only after a booking.
import { act, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import confetti from "../../assets/lottie/confetti.json";
import plane from "../../assets/lottie/plane.json";
import runner from "../../assets/lottie/runner.json";
import { Animation, Celebration } from "./Animation";

vi.mock("./AnimationPlayer", () => ({
  default: ({ name, play }: { name: string; play: boolean }) => <i data-testid="player" data-name={name} data-play={String(play)} />,
}));

function reduceMotion(on: boolean) {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: on && query.includes("reduce"),
    media: query,
    addEventListener: () => {},
    removeEventListener: () => {},
  }));
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

test("the files are Lottie animations of the expected length", () => {
  for (const [file, frames, loops] of [
    [plane, 90, true],
    [runner, 24, true],
    [confetti, 54, false],
  ] as const) {
    expect(file.v).toMatch(/^5\./);
    expect(file.op).toBe(frames);
    expect(file.layers.length).toBeGreaterThan(0);
    expect(loops).toBeDefined();
  }
});

test("plays normally and is hidden from screen readers", async () => {
  reduceMotion(false);
  const { container } = render(<Animation name="plane" className="h-10 w-10" />);
  const player = await screen.findByTestId("player");
  expect(player).toHaveAttribute("data-play", "true");
  expect(container.firstChild).toHaveAttribute("aria-hidden", "true");
});

test("with reduce motion: a still first frame, and no confetti", async () => {
  reduceMotion(true);
  render(<Animation name="runner" label="A runner" />);
  expect(await screen.findByTestId("player")).toHaveAttribute("data-play", "false");
  expect(screen.getByRole("img", { name: "A runner" })).toHaveAttribute("data-still", "true");

  const { container } = render(<Animation name="confetti" />);
  expect(container).toBeEmptyDOMElement();
});

test("confetti only after a booking, then it goes away", async () => {
  reduceMotion(false);
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const { rerender, container } = render(<Celebration burst={0} />);
  expect(container).toBeEmptyDOMElement(); // never on page load
  rerender(<Celebration burst={1} />);
  expect(await screen.findByTestId("player")).toHaveAttribute("data-name", "confetti");
  await act(async () => {
    vi.advanceTimersByTime(2_000);
  });
  expect(container).toBeEmptyDOMElement();
});
