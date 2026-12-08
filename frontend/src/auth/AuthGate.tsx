// AuthGate.tsx — Signs the user in before showing the app, and hands the token to apiClient.
// Called by: main.tsx.  Calls: @auth0/auth0-react, api/apiClient.ts, pages/LandingPage.tsx (signed out).
// Tested in: auth/AuthGate.test.tsx (Auth0 mocked).
// VITE_AUTH_MODE=local skips Auth0 entirely (development only; the backend refuses it in production).
//
// Two things a real Auth0 setup needs (both fixed 7 Dec 2026, found by the Auth0 path check):
//  * Coming back to the right page: "Sign in" remembers where the user was (appState.returnTo), so an
//    invite link (/join/<token>) opened while signed out still works after signing in.
//  * Staying signed in after a refresh on iPhone: Safari blocks the hidden iframe Auth0 would use, so
//    the session is kept with refresh tokens in localStorage (needs "Refresh Token Rotation" on in the
//    Auth0 application; docs/DEPLOY_CHECKLIST.md).

import { Auth0Provider, useAuth0 } from "@auth0/auth0-react";
import { useEffect, type ReactNode } from "react";
import { setTokenGetter } from "../api/apiClient";
import { LandingPage } from "../pages/LandingPage";
import { setSignOut } from "./session";

const AUTH_MODE = import.meta.env.VITE_AUTH_MODE ?? "local";

/** After Auth0 sends the user back: open the page they were on (only paths on this site). */
export function returnAfterSignIn(appState?: { returnTo?: string }) {
  const target = appState?.returnTo;
  const safe =
    typeof target === "string" &&
    target.startsWith("/") &&
    !target.startsWith("//")
      ? target
      : "/";
  window.history.replaceState({}, document.title, safe);
}

function Auth0Session({ children }: { children: ReactNode }) {
  const {
    isLoading,
    isAuthenticated,
    loginWithRedirect,
    getAccessTokenSilently,
    logout,
    error,
  } = useAuth0();

  useEffect(() => {
    setTokenGetter(async () => (await getAccessTokenSilently()) ?? null);
  }, [getAccessTokenSilently]);

  useEffect(() => {
    setSignOut(() => void logout({ logoutParams: { returnTo: window.location.origin } }));
  }, [logout]);

  if (isLoading) return <p className="p-8 text-muted">Signing you in…</p>;
  if (error)
    return (
      <p className="m-8 rounded-xl bg-care px-3 py-2 text-care-ink">
        Sign-in failed: {error.message}
      </p>
    );
  if (!isAuthenticated) {
    const signIn = () =>
      loginWithRedirect({
        appState: { returnTo: window.location.pathname + window.location.search },
      });
    return <LandingPage onSignIn={() => void signIn()} />;
  }
  return <>{children}</>;
}

export function AuthGate({ children }: { children: ReactNode }) {
  if (AUTH_MODE === "local") return <>{children}</>;
  return (
    <Auth0Provider
      domain={import.meta.env.VITE_AUTH0_DOMAIN}
      clientId={import.meta.env.VITE_AUTH0_CLIENT_ID}
      authorizationParams={{
        redirect_uri: window.location.origin,
        audience: import.meta.env.VITE_AUTH0_AUDIENCE,
      }}
      useRefreshTokens
      cacheLocation="localstorage"
      onRedirectCallback={returnAfterSignIn}
    >
      <Auth0Session>{children}</Auth0Session>
    </Auth0Provider>
  );
}
