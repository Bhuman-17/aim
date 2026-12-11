// PageTitle.tsx — Sets the browser tab title for the page it sits in ("Calendar · AIm"), so tabs,
// history and bookmarks say where you are, and screen readers announce the page.
// Called by: App.tsx (one per route).  Calls: document.title.
// Tested in: components/common/PageTitle.test.tsx.
import { useEffect } from "react";

export const SITE = "AIm";
export const HOME_TITLE = "AIm: plan anything · What's your AIm?";

export function pageTitle(title: string | null): string {
  return title ? `${title} · ${SITE}` : HOME_TITLE;
}

export function PageTitle({ title }: { title: string | null }) {
  useEffect(() => {
    document.title = pageTitle(title);
  }, [title]);
  return null;
}
