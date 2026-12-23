"use client";

// One status call decides what to show, and a 401 during a
// signed-in session re-checks it. Other 401s (a wrong password, the status call itself) are expected.
import { useCallback, useEffect, useRef, useState } from "react";
import { z } from "zod";
import { apiFetch, errorDetail } from "@/lib/api/fetch";
import {
  AUTH_UNAUTHORIZED_EVENT,
  clearAuthToken,
  setAuthToken,
  setCustomAuth,
} from "@/lib/auth/session";
import { AuthStatusSchema, deriveSession, type Session } from "@/lib/auth/status";

const LoginResponseSchema = z.object({ token: z.string().min(1) });
const UNVERIFIED: Session = { kind: "error", message: "Unable to verify the session." };

async function fetchSession(): Promise<Session> {
  try {
    const response = await apiFetch("/api/auth/status");
    if (!response.ok) return UNVERIFIED;
    const status = AuthStatusSchema.parse(await response.json());
    setCustomAuth(status.mode === "custom", status.logoutUrl ?? null);
    const session = deriveSession(status);
    if (session.kind === "login") clearAuthToken();
    if (session.kind === "redirect") window.location.assign(session.url);
    return session;
  } catch {
    return UNVERIFIED;
  }
}

export function useAuthSession() {
  const [session, setSession] = useState<Session | null>(null); // null while checking
  const current = useRef<Session | null>(null);

  const apply = useCallback((next: Session) => {
    current.current = next;
    setSession(next);
  }, []);
  const refresh = useCallback(() => fetchSession().then(apply), [apply]);

  useEffect(() => {
    void fetchSession().then(apply); // state is set in the callback, once the status arrives
    const onUnauthorized = () => {
      if (current.current?.kind === "signed-in") void refresh();
    };
    window.addEventListener(AUTH_UNAUTHORIZED_EVENT, onUnauthorized);
    return () => {
      window.removeEventListener(AUTH_UNAUTHORIZED_EVENT, onUnauthorized);
    };
  }, [apply, refresh]);

  /** Returns an error message, or null once signed in. */
  const login = useCallback(
    async (username: string, password: string): Promise<string | null> => {
      const response = await apiFetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password }),
      });
      if (!response.ok) return errorDetail(response, "Sign-in failed");
      const parsed = LoginResponseSchema.safeParse(await response.json());
      if (!parsed.success) return "Sign-in failed: the response had no token.";
      setAuthToken(parsed.data.token);
      await refresh();
      return null;
    },
    [refresh],
  );

  return { session, login };
}
