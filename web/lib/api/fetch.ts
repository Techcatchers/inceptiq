// The only place that calls fetch() (PRD 12 §7): feature api.ts modules go through `apiFetch`, or the
// typed client built on it. Same-origin: paths are /api/....
import { z } from "zod";
import {
  AUTH_UNAUTHORIZED_EVENT,
  clearAuthToken,
  getAuthToken,
  setAuthToken,
} from "@/lib/auth/session";

/** The caller's headers, plus our bearer token when built-in auth has given us one. */
function authorized(headers: HeadersInit | undefined, token: string | null): Headers {
  const merged = new Headers(headers);
  if (token) merged.set("Authorization", `Bearer ${token}`);
  return merged;
}

/** What a reply says about the session: that it's over (a 401), or a renewed token to keep. */
function followSession({ status, headers }: Response, sent: string | null): void {
  if (status === 401) {
    // A vendor session never gave us a token, so a 401 counts whether or not one was sent.
    clearAuthToken();
    window.dispatchEvent(new Event(AUTH_UNAUTHORIZED_EVENT));
    return;
  }
  const renewed = headers.get("X-Auth-Token");
  if (renewed && renewed !== sent) setAuthToken(renewed);
}

export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const sent = getAuthToken();
  const response = await fetch(path, { ...init, headers: authorized(init.headers, sent) });
  followSession(response, sent);
  return response;
}

const ProblemSchema = z.object({ detail: z.string() });

/**
 * What to tell the person about a failed response: the problem's `detail` when the backend sent one,
 * else the fallback with the status code.
 * @public
 */
export async function errorDetail(response: Response, fallback: string): Promise<string> {
  const problem = ProblemSchema.safeParse(await response.json().catch(() => null));
  return problem.success ? problem.data.detail : `${fallback} (HTTP ${String(response.status)})`;
}
