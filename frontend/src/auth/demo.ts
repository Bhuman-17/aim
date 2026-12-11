// demo.ts — "Explore a demo": a short-lived token for the shared, read-only demo account, kept for this
// browser tab only (sessionStorage), so closing the tab ends the demo.
// Called by: auth/AuthGate.tsx (uses a stored demo token instead of Auth0), pages/LandingPage.tsx
// ("Explore a demo" button), components/brand/DemoBanner.tsx (Leave demo).
// Calls: POST /api/v1/public/demo (backend core/demo.py), api/wake.ts fetchWithWakeup.
// Tested in: auth/demo.test.ts.
// The backend refuses every change from a demo token (403 with a friendly message), so the app shows
// the sample goals but can't save anything. VITE_DEMO_ENABLED=true shows the button; it must match
// DEMO_ENABLED on the backend.
import { API_URL } from "../api/config";
import { fetchWithWakeup } from "../api/wake";

export const DEMO_KEY = "aim.demo";
export const demoEnabled = import.meta.env.VITE_DEMO_ENABLED === "true";

export interface DemoSession {
  token: string;
  expires_at: string;
}

/** The demo session of this tab, or null (none, unreadable or expired). */
export function readDemo(now: Date = new Date()): DemoSession | null {
  try {
    const raw = sessionStorage.getItem(DEMO_KEY);
    if (!raw) return null;
    const demo = JSON.parse(raw) as DemoSession;
    if (typeof demo.token !== "string" || !(new Date(demo.expires_at) > now)) {
      sessionStorage.removeItem(DEMO_KEY);
      return null;
    }
    return demo;
  } catch {
    sessionStorage.removeItem(DEMO_KEY);
    return null;
  }
}

/** Ask the backend for a demo token and keep it for this tab. Throws with a readable message. */
export async function startDemo(): Promise<DemoSession> {
  const response = await fetchWithWakeup(`${API_URL}/public/demo`, { method: "POST" });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.message && response.status === 429 ? body.message : "The demo isn't available right now.");
  }
  const demo = (await response.json()) as DemoSession;
  sessionStorage.setItem(DEMO_KEY, JSON.stringify(demo));
  return demo;
}

export function leaveDemo(): void {
  sessionStorage.removeItem(DEMO_KEY);
  window.location.assign("/");
}
