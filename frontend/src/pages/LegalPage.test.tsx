// LegalPage.test.tsx — Each legal page shows the template note; the AI disclaimer uses the app's exact
// disclaimer texts; unknown slugs fall back to the privacy policy; only /legal/<slug> paths match.
import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CONSENT_BODY, PLAN_PREVIEW_LINE } from "../content/disclaimers";
import { LEGAL_DOCS, TEMPLATE_NOTE } from "../content/legal";
import { LegalPage, legalSlug } from "./LegalPage";

describe("LegalPage", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("the Contact page shows the support email the server has", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ support_email: "help@aim.example" }) });
    vi.stubGlobal("fetch", fetchMock);
    render(<LegalPage slug="contact" />);
    expect(await screen.findByRole("link", { name: "help@aim.example" })).toHaveAttribute("href", "mailto:help@aim.example");
    expect(fetchMock.mock.calls[0][0]).toMatch(/\/public\/contact$/);
  });

  it("without a support email the Contact page says what to use instead", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => ({ support_email: null }) }));
    render(<LegalPage slug="contact" />);
    expect(await screen.findByText(/in-app feedback/)).toBeInTheDocument();
  });

  it.each(LEGAL_DOCS.map((d) => [d.slug, d.title]))("%s shows its title and the template note", (slug, title) => {
    render(<LegalPage slug={slug} />);
    expect(screen.getByRole("heading", { level: 1, name: title })).toBeInTheDocument();
    expect(screen.getByRole("note")).toHaveTextContent(TEMPLATE_NOTE);
    expect(document.title).toBe(`${title} · AIm`);
  });

  it("the AI disclaimer quotes the in-app texts word for word", () => {
    render(<LegalPage slug="ai-disclaimer" />);
    for (const text of [...CONSENT_BODY, PLAN_PREVIEW_LINE]) expect(screen.getByText(text)).toBeInTheDocument();
  });

  it("an unknown page shows the privacy policy", () => {
    render(<LegalPage slug="nope" />);
    expect(screen.getByRole("heading", { level: 1, name: "Privacy policy" })).toBeInTheDocument();
  });

  it("matches only /legal/<slug>", () => {
    expect(legalSlug("/legal/terms")).toBe("terms");
    expect(legalSlug("/legal/terms/")).toBe("terms");
    expect(legalSlug("/legal")).toBeNull();
    expect(legalSlug("/goals/legal/terms")).toBeNull();
  });
});
