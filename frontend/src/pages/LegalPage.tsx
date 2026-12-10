// LegalPage.tsx — /legal/privacy, /legal/terms, /legal/ai-disclaimer, /legal/contact. Public: it renders
// before sign-in (main.tsx mounts it on its own for /legal/* paths), so the landing footer and the consent
// screen can link here. Plain <a> links, so it also works from inside the signed-in app.
// Called by: main.tsx.  Calls: content/legal.ts.  Tested in: pages/LegalPage.test.tsx, e2e/legal.spec.ts.
import { useEffect } from "react";
import { AimMark } from "../components/brand/AimLogo";
import { LAST_UPDATED, LEGAL_DOCS, TEMPLATE_NOTE, legalDoc } from "../content/legal";

export function LegalLinks({ className = "" }: { className?: string }) {
  return (
    <nav aria-label="Legal" className={`flex flex-wrap gap-x-4 gap-y-1 ${className}`}>
      {LEGAL_DOCS.map((d) => (
        <a key={d.slug} href={`/legal/${d.slug}`} className="inline-flex min-h-11 items-center underline-offset-2 hover:underline">
          {d.title}
        </a>
      ))}
    </nav>
  );
}

export function LegalPage({ slug }: { slug: string }) {
  const doc = legalDoc(slug) ?? LEGAL_DOCS[0];
  useEffect(() => {
    document.title = `${doc.title} · AIm`;
  }, [doc.title]);

  return (
    <div className="min-h-dvh bg-bg">
      <header className="mx-auto flex max-w-3xl items-center justify-between gap-3 px-5 py-4">
        <a href="/" className="inline-flex min-h-11 items-center gap-2 font-display text-lg font-bold no-underline">
          <AimMark size={32} /> AIm
        </a>
        <a href="/" className="inline-flex min-h-11 items-center text-sm text-muted underline">
          Back to AIm
        </a>
      </header>
      <main className="mx-auto flex max-w-3xl flex-col gap-6 px-5 pb-10">
        <p role="note" className="rounded-xl bg-care px-3 py-2 text-sm font-medium text-care-ink">
          {TEMPLATE_NOTE}
        </p>
        <div>
          <h1 className="font-display text-3xl font-bold">{doc.title}</h1>
          <p className="mt-1 text-muted">{doc.intro}</p>
          <p className="mt-1 text-xs text-muted">Last updated {LAST_UPDATED}</p>
        </div>
        {doc.sections.map((s) => (
          <section key={s.heading} aria-labelledby={`h-${slugify(s.heading)}`} className="flex flex-col gap-2">
            <h2 id={`h-${slugify(s.heading)}`} className="text-lg font-semibold">
              {s.heading}
            </h2>
            {s.paragraphs?.map((p) => (
              <p key={p} className="leading-relaxed">
                {p}
              </p>
            ))}
            {s.list && (
              <ul className="ml-5 list-disc space-y-1.5 leading-relaxed">
                {s.list.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            )}
          </section>
        ))}
        <LegalLinks className="border-t border-border pt-4 text-sm" />
      </main>
    </div>
  );
}

const slugify = (text: string) => text.toLowerCase().replace(/[^a-z0-9]+/g, "-");

/** The slug of a /legal/<slug> path, or null for any other page. */
export function legalSlug(pathname: string): string | null {
  const match = /^\/legal\/([a-z-]+)\/?$/.exec(pathname);
  return match ? match[1] : null;
}
