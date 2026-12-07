// useMediaQuery.ts — True while a CSS media query matches (e.g. "(min-width: 768px)"), updating live.
// Called by: components/calendar/WeekCalendar.tsx.  Tested in: by hand (jsdom has no layout).
import { useEffect, useState } from "react";

export function useMediaQuery(query: string): boolean {
  const get = () => typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia(query).matches;
  const [matches, setMatches] = useState(get);

  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    const list = window.matchMedia(query);
    const onChange = () => setMatches(list.matches);
    onChange();
    list.addEventListener("change", onChange);
    return () => list.removeEventListener("change", onChange);
  }, [query]);

  return matches;
}
