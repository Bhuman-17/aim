// phoneChecks.ts — The phone checks every e2e phone spec runs on the page as it stands:
//   * no sideways scrolling;
//   * no control cut off at the screen edge;
//   * tap targets at least 44 x 44 px (buttons, links outside running text, fields, selects, summaries);
//   * axe (WCAG 2.1 A and AA rules): no serious or critical problems (minor ones are printed only).
// Called by: e2e/phone-a11y.spec.ts, e2e/phone-states.spec.ts.  Calls: @axe-core/playwright.
// Tested in: those specs.
import AxeBuilder from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";

interface Box { what: string; x: number; right: number; width: number; height: number }

/** Every visible control on the page, with its box (in CSS px). Links inside running text are left out:
 * WCAG's target-size rule exempts them, and the text around them sets their height. */
function controls(page: Page): Promise<Box[]> {
  return page.evaluate(() => {
    const selector = "button, a[href], input:not([type=checkbox]):not([type=radio]):not([type=hidden]), select, textarea, summary";
    return [...document.querySelectorAll<HTMLElement>(selector)]
      .filter((el) => {
        const style = getComputedStyle(el);
        const r = el.getBoundingClientRect();
        const hidden = style.visibility === "hidden" || style.display === "none" || r.width === 0 || r.height === 0;
        const srOnly = r.width <= 1 && r.height <= 1;
        const inText = el.tagName === "A" && el.closest("p") !== null;
        return !hidden && !srOnly && !inText && !el.closest(".fc-view-harness"); // the grid itself: by hand
      })
      .map((el) => {
        const r = el.getBoundingClientRect();
        const name = (el.getAttribute("aria-label") ?? el.textContent ?? "").trim().slice(0, 40);
        return { what: `${el.tagName.toLowerCase()} "${name}"`, x: r.left, right: r.right, width: r.width, height: r.height };
      });
  });
}

/** Runs all four checks; `label` names the page or state in the messages. */
export async function checkPhonePage(page: Page, label: string): Promise<void> {
  const width = await page.evaluate(() => window.innerWidth);
  expect(await page.evaluate(() => document.documentElement.scrollWidth), `${label}: sideways scroll`).toBeLessThanOrEqual(width);

  const boxes = await controls(page);
  expect(boxes.length).toBeGreaterThan(0);
  const cut = boxes.filter((b) => b.x < -0.5 || b.right > width + 0.5).map((b) => b.what);
  expect(cut, `${label}: controls cut off at the screen edge`).toEqual([]);
  const small = boxes.filter((b) => b.height < 43.5 || b.width < 43.5).map((b) => `${b.what} ${Math.round(b.width)}x${Math.round(b.height)}`);
  expect(small, `${label}: tap targets under 44 x 44 px`).toEqual([]);

  // Legacy mode: one axe.run in the page itself. The default mode opens an extra blank page to merge
  // frame results, and WebKit closed the browser or hung on it (random e2e failures, 11-12 Dec). AIm's
  // pages have no cross-origin frames, so the check itself is the same.
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .setLegacyMode(true)
    .analyze();
  const serious = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  const minor = results.violations.filter((v) => !serious.includes(v));
  if (minor.length) console.log(`${label}: minor axe findings: ${minor.map((v) => `${v.id} (${v.nodes.length})`).join(", ")}`);
  expect(
    serious.map((v) => `${v.id}: ${v.help} -> ${v.nodes.slice(0, 3).map((n) => n.target.join(" ")).join(" | ")}`),
    `${label}: serious or critical axe findings`,
  ).toEqual([]);
}
