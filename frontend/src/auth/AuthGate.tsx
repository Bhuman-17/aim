// AuthGate.tsx — Signs the user in before showing the app, and hands the token to apiClient.
// Called by: main.tsx.  Calls: @auth0/auth0-react, api/apiClient.ts.
// VITE_AUTH_MODE=local skips Auth0 entirely (development only; the backend refuses it in production).

import { Auth0Provider, useAuth0 } from "@auth0/auth0-react";
import { useEffect, type ReactNode } from "react";
import { setTokenGetter } from "../api/apiClient";
import { AimMark, AimWordmark } from "../components/brand/AimLogo";

const AUTH_MODE = import.meta.env.VITE_AUTH_MODE ?? "local";

function Auth0Session({ children }: { children: ReactNode }) {
  const { isLoading, isAuthenticated, loginWithRedirect, getAccessTokenSilently, error } = useAuth0();

  useEffect(() => {
    setTokenGetter(async () => (await getAccessTokenSilently()) ?? null);
  }, [getAccessTokenSilently]);

  if (isLoading) return <p className="p-8 text-muted">Signing you in…</p>;
  if (error) return <p className="m-8 rounded-xl bg-care px-3 py-2 text-care-ink">Sign-in failed: {error.message}</p>;
  if (!isAuthenticated) {
    return (
      <div className="flex min-h-dvh flex-col items-center justify-center gap-4 p-8">
        <div className="flex items-center gap-3">
          <AimMark size={48} />
          <AimWordmark className="text-3xl" />
        </div>
        <h1 className="text-center text-4xl font-bold tracking-tight">
          What's your <span className="text-accent">AI</span>m?
        </h1>
        <p className="max-w-sm text-center text-muted">
          Tell it any goal. AIm asks a few questions, builds a plan with sources and fits it around your real life.
        </p>
        <button className="min-h-11 rounded-xl bg-accent px-6 font-medium text-white" onClick={() => loginWithRedirect()}>
          Sign in
        </button>
      </div>
    );
  }
  return <>{children}</>;
}

export function AuthGate({ children }: { children: ReactNode }) {
  if (AUTH_MODE === "local") return <>{children}</>;
  return (
    <Auth0Provider
      domain={import.meta.env.VITE_AUTH0_DOMAIN}
      clientId={import.meta.env.VITE_AUTH0_CLIENT_ID}
      authorizationParams={{ redirect_uri: window.location.origin, audience: import.meta.env.VITE_AUTH0_AUDIENCE }}
    >
      <Auth0Session>{children}</Auth0Session>
    </Auth0Provider>
  );
}
