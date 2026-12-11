// make_icons.mjs — Draws the PWA icons, the Apple touch icon and the share-preview (Open Graph) image
// from the AIm logo, with headless Chromium (Playwright, already a dev dependency).
// Called by: a person, by hand: `cd frontend && node scripts/make_icons.mjs` (after a logo change).
// Calls: public/aim-icon.svg.  Writes: public/icons/*.png, public/og-image.png.
// Tested in: e2e/pwa.spec.ts checks the manifest's icons exist.
import { chromium } from "@playwright/test";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("..", import.meta.url));
const svg = readFileSync(`${root}public/aim-icon.svg`, "utf8");
// The mark alone (no rounded tile), for the maskable icon's full-bleed background.
const mark = svg.replace(/<rect[^>]*\/>/, "");

const page = async (browser, width, height, html) => {
  const p = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 });
  await p.setContent(`<!doctype html><html><body style="margin:0">${html}</body></html>`);
  return p;
};

const browser = await chromium.launch();
try {
  for (const size of [192, 512]) {
    const p = await page(browser, size, size, svg.replace("<svg ", `<svg width="${size}" height="${size}" `));
    await p.screenshot({ path: `${root}public/icons/icon-${size}.png`, omitBackground: true });
  }
  // Maskable: the logo inside the central 60 % safe zone on a full square of the brand colour.
  {
    const size = 512;
    const inner = Math.round(size * 0.6);
    const html = `<div style="width:${size}px;height:${size}px;background:#4338CA;display:flex;align-items:center;justify-content:center">${mark.replace("<svg ", `<svg width="${inner}" height="${inner}" `)}</div>`;
    const p = await page(browser, size, size, html);
    await p.screenshot({ path: `${root}public/icons/maskable-512.png` });
  }
  // Apple touch icon: square, no transparency (iOS rounds the corners itself).
  {
    const size = 180;
    const html = `<div style="width:${size}px;height:${size}px;background:#4338CA;display:flex;align-items:center;justify-content:center">${mark.replace("<svg ", `<svg width="${Math.round(size * 0.8)}" height="${Math.round(size * 0.8)}" `)}</div>`;
    const p = await page(browser, size, size, html);
    await p.screenshot({ path: `${root}public/icons/apple-touch-icon.png` });
  }
  // Share preview, 1200 x 630.
  {
    const html = `
      <div style="width:1200px;height:630px;box-sizing:border-box;padding:72px 80px;background:#FBFBFE;font-family:'Segoe UI',Inter,Arial,sans-serif;color:#1B1D2E;display:flex;flex-direction:column;justify-content:space-between">
        <div style="display:flex;align-items:center;gap:20px">
          ${svg.replace("<svg ", '<svg width="88" height="88" ')}
          <span style="font-size:56px;font-weight:700;letter-spacing:-1px">AIm</span>
        </div>
        <div>
          <div style="font-size:72px;font-weight:700;line-height:1.05;letter-spacing:-2px;max-width:980px">What's your <span style="color:#4F46E5">AI</span>m?</div>
          <div style="margin-top:24px;font-size:34px;color:#4A4E6A;max-width:1000px">Type any goal. Get a realistic plan with a source for every step, fitted into your real calendar.</div>
        </div>
        <div style="font-size:26px;color:#6B6F8A">Exams · fitness · trips · projects · anything legitimate</div>
      </div>`;
    const p = await page(browser, 1200, 630, html);
    await p.screenshot({ path: `${root}public/og-image.png` });
  }
} finally {
  await browser.close();
}
console.log("Icons and share image written to public/.");
