// setup.ts — Runs before every frontend test: adds matchers like toHaveTextContent.
import "@testing-library/jest-dom/vitest";
import { configure } from "@testing-library/react";
import { vi } from "vitest";

// findBy*/waitFor wait up to 1 s by default. With the whole suite running in parallel, jsdom role
// queries can take longer than that on a busy laptop (seen: the first findByRole of a file timing out
// once in three full runs), so they wait up to 5 s. A test that passes still passes as soon as the
// element appears; only the give-up time is longer.
configure({ asyncUtilTimeout: 5000 });

// jsdom has no ResizeObserver (every real browser does); Recharts' ResponsiveContainer needs one.
// This stub never reports a size, so charts render their frame, legend and table view but no plot.
class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= ResizeObserverStub as unknown as typeof ResizeObserver;

// lottie-web draws on a <canvas> as soon as it loads, which jsdom doesn't have. The animations are
// decoration (components/common/Animation.tsx); their own test checks the files and the reduced-motion
// rules with a stand-in player. Everywhere else the player renders nothing.
vi.mock("lottie-react", () => ({ LottieLight: () => null }));
