// AuthGate.test.tsx — The Auth0 sign-in gate (VITE_AUTH_MODE=auth0) with the Auth0 SDK mocked:
// "Sign in" remembers the page (so an invite link survives signing in), coming back opens it (never
// another site), sessions survive a refresh (refresh tokens), and the token reaches apiClient.
import { fireEvent, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

const login = vi.fn();
const providerProps: Record<string, unknown>[] = [];
let session = { isLoading: false, isAuthenticated: false, error: undefined as Error | undefined };

vi.mock("@auth0/auth0-react", () => ({
  Auth0Provider: (props: Record<string, unknown> & { children: ReactNode }) => {
    providerProps.push(props);
    return props.children;
  },
  useAuth0: () => ({ ...session, loginWithRedirect: login, getAccessTokenSilently: async () => "token-123" }),
}));

beforeEach(() => {
  vi.stubEnv("VITE_AUTH_MODE", "auth0");
  vi.stubEnv("VITE_AUTH0_DOMAIN", "aim-test.eu.auth0.com");
  vi.stubEnv("VITE_AUTH0_CLIENT_ID", "test-client");
  vi.stubEnv("VITE_AUTH0_AUDIENCE", "https://api.aim.test");
  vi.resetModules();
  login.mockReset();
  providerProps.length = 0;
  session = { isLoading: false, isAuthenticated: false, error: undefined };
});
afterEach(() => {
  vi.unstubAllEnvs();
  window.history.replaceState({}, "", "/");
});

async function gate() {
  const { AuthGate } = await import("./AuthGate");
  return AuthGate;
}

test("signing in from an invite link comes back to that link", async () => {
  window.history.replaceState({}, "", "/join/abc123?x=1");
  const AuthGate = await gate();
  render(<AuthGate>app</AuthGate>);
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(login).toHaveBeenCalledWith({ appState: { returnTo: "/join/abc123?x=1" } });

  const { returnAfterSignIn } = await import("./AuthGate");
  window.history.replaceState({}, "", "/?code=xyz&state=abc"); // where Auth0 sends the user back
  returnAfterSignIn({ returnTo: "/join/abc123?x=1" });
  expect(window.location.pathname + window.location.search).toBe("/join/abc123?x=1");
});

test("coming back never opens another site", async () => {
  const { returnAfterSignIn } = await import("./AuthGate");
  for (const bad of ["https://evil.example/", "//evil.example/x", undefined]) {
    returnAfterSignIn(bad === undefined ? undefined : { returnTo: bad });
    expect(window.location.pathname).toBe("/");
    expect(window.location.host).toBe("localhost:3000");
  }
});

test("the provider keeps the session across a refresh and asks for the API audience", async () => {
  const AuthGate = await gate();
  render(<AuthGate>app</AuthGate>);
  const props = providerProps[0];
  expect(props.domain).toBe("aim-test.eu.auth0.com");
  expect(props.clientId).toBe("test-client");
  expect(props.useRefreshTokens).toBe(true);
  expect(props.cacheLocation).toBe("localstorage");
  expect(props.authorizationParams).toEqual({ redirect_uri: window.location.origin, audience: "https://api.aim.test" });
});

test("signed in: the app shows and requests carry the token", async () => {
  session = { isLoading: false, isAuthenticated: true, error: undefined };
  const AuthGate = await gate();
  const { authHeaders } = await import("../api/apiClient");
  render(<AuthGate>the app</AuthGate>);
  expect(screen.getByText("the app")).toBeInTheDocument();
  expect(await authHeaders()).toMatchObject({ Authorization: "Bearer token-123" });
});
