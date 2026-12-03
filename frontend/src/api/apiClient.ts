// apiClient.ts — The one place that talks HTTP to the backend.
// Called by: src/api/*Api.ts.  Calls: fetch, with the Auth0 token when AUTH_MODE=auth0.
// Errors from the backend ({code, message}) become an ApiError with a readable message.

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000/api/v1";

type TokenGetter = () => Promise<string | null>;
let getToken: TokenGetter = async () => null;

/** Called once by AuthGate so every request carries the signed-in user's token. */
export function setTokenGetter(getter: TokenGetter): void {
  getToken = getter;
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

export async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = await getToken();
  const response = await fetch(`${API_URL}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
  });

  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const message = body.message ?? body.detail?.[0]?.msg ?? "Something went wrong.";
    throw new ApiError(response.status, body.code ?? "error", message);
  }
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}
