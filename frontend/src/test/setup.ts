// setup.ts — Runs before every frontend test: adds matchers like toHaveTextContent.
import "@testing-library/jest-dom/vitest";

// jsdom has no ResizeObserver (every real browser does); Recharts' ResponsiveContainer needs one.
// This stub never reports a size, so charts render their frame, legend and table view but no plot.
class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= ResizeObserverStub as unknown as typeof ResizeObserver;
