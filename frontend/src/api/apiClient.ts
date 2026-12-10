// apiClient.ts — The one place that talks HTTP to the backend.
// Called by: src/api/*Api.ts.  Calls: api/wake.ts fetchWithWakeup (rides out a sleeping server),
// with the Auth0 token when AUTH_MODE=auth0.
// Errors from the backend ({code, message}) become an ApiError with a readable message;
// isLimitReached() tells a used-up daily AI limit apart from a real error. apiDownload() fetches a
// file (e.g. the .ics export) with the same token and returns it as a Blob.

import { API_URL } from "./config";
import { fetchWithWakeup } from "./wake";

type TokenGetter = () => Promise<string | null>;
let getToken: TokenGetter = async () => null;

/** Called once by AuthGate so every request carries the signed-in user's token. */
export function setTokenGetter(getter: TokenGetter): void {
  getToken = getter;
}

/** The daily AI limit is used up (backend cost guard, 429 "limit_reached"): show it calmly, not as an error. */
export function isLimitReached(error: unknown): boolean {
  return error instanceof ApiError && error.code === "limit_reached";
}

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

/** Headers every request needs: JSON + the signed-in user's token (used by the chat stream too). */
export async function authHeaders(): Promise<Record<string, string>> {
  const token = await getToken();
  return { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) };
}

export { API_URL };

export async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetchWithWakeup(`${API_URL}${path}`, {
    ...options,
    headers: { ...(await authHeaders()), ...options.headers },
  });

  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const message = body.message ?? body.detail?.[0]?.msg ?? "Something went wrong.";
    throw new ApiError(response.status, body.code ?? "error", message);
  }
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

/** A file from the backend (same auth and errors as apiRequest), e.g. GET /goals/{id}/export.ics.
 *  With `options` it can POST too (POST /voice/speak returns audio). */
export async function apiDownload(path: string, options: RequestInit = {}): Promise<Blob> {
  const response = await fetchWithWakeup(`${API_URL}${path}`, {
    ...options,
    headers: { ...(await authHeaders()), ...options.headers },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new ApiError(response.status, body.code ?? "error", body.message ?? "The file couldn't be downloaded.");
  }
  return response.blob();
}
