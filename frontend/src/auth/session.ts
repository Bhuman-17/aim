// session.ts — Signing out from anywhere in the app, without importing Auth0 everywhere.
// Called by: pages/SettingsPage.tsx (Sign out), components/account/DeleteAccountSection.tsx (after deleting).
// Calls: whatever AuthGate registers (Auth0 logout in auth0 mode).
// Tested in: components/account/DeleteAccountSection.test.tsx.
// In local mode (development) there is no session to end: signing out just reloads the app.

type SignOut = () => void;

let current: SignOut = () => window.location.assign("/");

export function setSignOut(fn: SignOut): void {
  current = fn;
}

export function signOut(): void {
  current();
}

/** Auth0 mode has a real session to end; local mode (development) does not. */
export const canSignOut = (import.meta.env.VITE_AUTH_MODE ?? "local") === "auth0";
