// Animation.tsx — AIm's three small animations: a paper plane (AIm is working), a runner (empty
// states: "start something"), and confetti (a plan was just booked). Decorative unless given a label.
// With "reduce motion" on, the plane and runner show their first frame as a still picture and the
// confetti doesn't appear at all. The player loads only when an animation is first shown.
// Called by: pages/ChatPage.tsx (plane, confetti), pages/HomePage.tsx (runner).
// Calls: components/common/AnimationPlayer.tsx (lazy), hooks/useMediaQuery.ts.
// Tested in: components/common/Animation.test.tsx. Credits: assets/lottie/CREDITS.md.
import { lazy, Suspense, useEffect, useState } from "react";
import { useMediaQuery } from "../../hooks/useMediaQuery";
import type { AnimationName } from "./AnimationPlayer";

const Player = lazy(() => import("./AnimationPlayer"));
const CONFETTI_MS = 1_900;

export function Animation({ name, className = "", label }: { name: AnimationName; className?: string; label?: string }) {
  const reduced = useMediaQuery("(prefers-reduced-motion: reduce)");
  if (name === "confetti" && reduced) return null;
  return (
    <span
      className={`inline-block ${className}`}
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      data-animation={name}
      data-still={reduced || undefined}
    >
      <Suspense fallback={null}>
        <Player name={name} play={!reduced} />
      </Suspense>
    </span>
  );
}

/** Confetti over the page for a moment each time `burst` goes up (never on page load). */
export function Celebration({ burst }: { burst: number }) {
  const [shown, setShown] = useState(0);
  useEffect(() => {
    if (burst === 0) return;
    setShown(burst);
    const timer = setTimeout(() => setShown(0), CONFETTI_MS);
    return () => clearTimeout(timer);
  }, [burst]);
  if (!shown) return null;
  return (
    <div className="pointer-events-none fixed inset-0 z-50 flex items-center justify-center" aria-hidden="true">
      <Animation key={shown} name="confetti" className="h-72 w-72" />
    </div>
  );
}
