// config.ts — Where the API lives (VITE_API_URL), in one place.
// Called by: api/apiClient.ts, api/wake.ts.  Calls: nothing.  Tested in: (a constant).
export const API_URL: string = import.meta.env.VITE_API_URL ?? "http://localhost:8000/api/v1";
