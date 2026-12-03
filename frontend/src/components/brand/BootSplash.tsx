// BootSplash.tsx — The 1.6-second boot animation, shown once per browser session.
// Called by: main.tsx (wraps the app).  Calls: AimLogo.tsx, bootSplash.css.
// Rules: never shown again in the same session (sessionStorage), skipped entirely for
// "reduce motion" users, and the app loads underneath so it never slows anything down.
import { useEffect, useState, type ReactNode } from "react";
import { AimMark } from "./AimLogo";
import "./bootSplash.css";

const SEEN_KEY = "aim.bootSeen";
const DURATION_MS = 1600;

function shouldShow(): boolean {
  try {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return false;
    return sessionStorage.getItem(SEEN_KEY) !== "1";
  } catch {
    return false; // storage blocked: just skip the animation
  }
}

export function BootSplash({ children }: { children: ReactNode }) {
  const [visible, setVisible] = useState(shouldShow);

  useEffect(() => {
    if (!visible) return;
    try {
      sessionStorage.setItem(SEEN_KEY, "1");
    } catch {
      /* ignore */
    }
    const timer = window.setTimeout(() => setVisible(false), DURATION_MS);
    return () => window.clearTimeout(timer);
  }, [visible]);

  return (
    <>
      {children}
      {visible && (
        <div className="aim-splash" role="presentation" onClick={() => setVisible(false)}>
          <AimMark size={132} animated />
          <div className="aim-rise">
            <span className="aim-word">
              <span className="aim-word-ai">AI</span>m
            </span>
            <span className="aim-tagline">What's your AIm?</span>
          </div>
        </div>
      )}
    </>
  );
}
