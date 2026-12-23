"use client";

// Home's starter suggestions (ADR 0009 §6). The GET never generates, so it's polled every 5 s only
// while a run is preparing, and not re-read on focus.
import { ApiError } from "@/lib/api/client";
import { useMutation, useQuery, useQueryClient } from "@/lib/query";
import {
  dismissSuggestion,
  fetchSuggestions,
  refreshSuggestions,
  undismissSuggestion,
} from "./suggest-api";
import type { Suggestions } from "./suggest-schemas";

const SUGGESTIONS_POLL_MS = 5_000;
export const suggestionsKey = (pid: string) => ["suggestions", pid] as const;

export const useSuggestions = (pid: string) =>
  useQuery({
    queryKey: suggestionsKey(pid),
    queryFn: () => fetchSuggestions(pid),
    refetchOnWindowFocus: false,
    refetchInterval: (query) =>
      query.state.data?.state === "preparing" ? SUGGESTIONS_POLL_MS : false,
  });

/** Queue a new run; a 409 (one is already queued or running) is the same as a 202. Either way the
 * list is read again, which shows it preparing and starts the poll. */
export function useRefreshSuggestions(pid: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () =>
      refreshSuggestions(pid).catch((error: unknown) => {
        if (!(error instanceof ApiError && error.status === 409)) throw error;
      }),
    onSettled: () => client.invalidateQueries({ queryKey: suggestionsKey(pid) }),
  });
}

/** Dismiss one (POST), or undo it (DELETE). Call `mutateAsync` per row: several can be in flight. The
 * list isn't read again: Home holds the row for its Undo window, then drops it from the cache. */
export const useDismissSuggestion = (pid: string) =>
  useMutation({
    mutationFn: ({ id, undo }: { id: string; undo?: boolean }) =>
      undo ? undismissSuggestion(pid, id) : dismissSuggestion(pid, id),
  });

/** Drop a dismissed suggestion from the cached set, once its Undo window has closed. */
export function useForgetSuggestion(pid: string) {
  const client = useQueryClient();
  return (id: string) => {
    client.setQueryData<Suggestions>(
      suggestionsKey(pid),
      (old) => old && { ...old, items: old.items.filter((s) => s.id !== id) },
    );
  };
}
