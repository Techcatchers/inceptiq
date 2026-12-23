"use client";

// The one TanStack Query entry point (PRD 12 §7). Features import these, never the library.
import { focusManager, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, useEffect, useState, type ReactNode } from "react";
import { AUTH_UNAUTHORIZED_EVENT } from "@/lib/auth/session";

// TanStack refetches on `visibilitychange` only; add window `focus`, so returning from another window
// (GitHub's settings, opened in a new one) refreshes too (ADR 0002 §4). In-flight fetches are deduped.
focusManager.setEventListener((handleFocus) => {
  if (typeof window === "undefined") return undefined; // the build-time prerender
  const onFocus = () => {
    handleFocus();
  };
  window.addEventListener("visibilitychange", onFocus);
  window.addEventListener("focus", onFocus);
  return () => {
    window.removeEventListener("visibilitychange", onFocus);
    window.removeEventListener("focus", onFocus);
  };
});

// The app's one client, so sign-out can drop what the last user loaded.
let current: QueryClient | null = null;

/** Forget every cached response: on sign-out, and whenever the API answers 401. */
export function clearQueries(): void {
  current?.clear();
}

/** `retry` is for tests, which want failures at once. */
export function QueryProvider({
  children,
  retry = 1,
}: {
  children: ReactNode;
  retry?: number | false;
}) {
  const [client] = useState(
    () => new QueryClient({ defaultOptions: { queries: { retry, staleTime: 5_000 } } }),
  );
  useEffect(() => {
    current = client;
    window.addEventListener(AUTH_UNAUTHORIZED_EVENT, clearQueries);
    return () => {
      window.removeEventListener(AUTH_UNAUTHORIZED_EVENT, clearQueries);
      current = null;
    };
  }, [client]);
  return createElement(QueryClientProvider, { client }, children);
}

export {
  keepPreviousData,
  useInfiniteQuery,
  useIsMutating,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

interface QueryLike {
  isError: boolean;
  isPending: boolean;
  error: unknown;
  refetch: () => Promise<unknown>;
}

/** Several queries as one view's state: the first failure (with a retry for it), or still loading. */
export function combine(queries: QueryLike[]): {
  failure: { error: unknown; retry: () => void } | null;
  pending: boolean;
} {
  const failed = queries.find((q) => q.isError);
  return {
    failure: failed ? { error: failed.error, retry: () => void failed.refetch() } : null,
    pending: queries.some((q) => q.isPending),
  };
}
