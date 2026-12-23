"use client";

// Queries and actions for the Knowledge base (ADR 0017 §2, §4). Lists page by cursor, 50 at a time.
// The sources re-read every few seconds while a repo or model is queued or reading (Sync now, Re-index),
// and stop once every read has settled. Sync now itself is features/integrations' useSyncNow.
import { useEffect, useEffectEvent } from "react";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@/lib/query";
import {
  fetchContracts,
  fetchDecision,
  fetchDecisions,
  fetchEntry,
  fetchNeighbours,
  fetchNodes,
  fetchSources,
  purgeConnection,
  reindexConnection,
  retireDecision,
  type DecisionFilter,
  type NodeFilter,
} from "./api";
import { DECISION_STATES, type DecisionState } from "./decisions";
import { busy } from "./health";
import { isStatus, searchable } from "./helpers";

const POLL_MS = 3_000;
const KB = ["kb"] as const;
const sourcesKey = (projectId: string) => [...KB, "sources", projectId] as const;

export function useKbSources(projectId: string) {
  return useQuery({
    queryKey: sourcesKey(projectId),
    queryFn: () => fetchSources(projectId),
    refetchInterval: (query) => (busy(query.state.data?.sources) ? POLL_MS : false),
  });
}

/** A cursor the API no longer takes (422) starts the list again from the first page. */
function useStaleCursor(
  query: { isFetchNextPageError: boolean; error: unknown },
  reset: () => Promise<void>,
) {
  const stale = query.isFetchNextPageError && isStatus(query.error, 422);
  const restart = useEffectEvent(() => void reset());
  useEffect(() => {
    if (stale) restart();
  }, [stale]);
}

/** Browse: `q` under 2 characters doesn't search, so the filters alone apply. */
export function useKbNodes(projectId: string, filter: NodeFilter) {
  const client = useQueryClient();
  const sent = { ...filter, q: searchable(filter.q) ? filter.q?.trim() : null };
  const queryKey = [...KB, "nodes", projectId, sent];
  const query = useInfiniteQuery({
    queryKey,
    queryFn: ({ pageParam }) => fetchNodes(projectId, sent, pageParam),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor,
  });
  useStaleCursor(query, () => client.resetQueries({ queryKey: [...KB, "nodes", projectId] }));
  return {
    ...query,
    items: query.data?.pages.flatMap((p) => p.items) ?? [],
    total: query.data?.pages[0]?.total ?? 0,
  };
}

export const useKbEntry = (projectId: string, id: number) =>
  useQuery({ queryKey: [...KB, "entry", projectId, id], queryFn: () => fetchEntry(projectId, id) });

export const useKbNeighbours = (projectId: string, id: number) =>
  useQuery({
    queryKey: [...KB, "neighbours", projectId, id],
    queryFn: () => fetchNeighbours(projectId, id),
  });

export function useKbDecisions(filter: DecisionFilter) {
  const client = useQueryClient();
  const query = useInfiniteQuery({
    queryKey: [...KB, "decisions", filter],
    queryFn: ({ pageParam }) => fetchDecisions(filter, pageParam),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor,
  });
  useStaleCursor(query, () => client.resetQueries({ queryKey: [...KB, "decisions"] }));
  return {
    ...query,
    rows: query.data?.pages.flatMap((p) => p.items) ?? [],
    total: query.data?.pages[0]?.total ?? 0,
  };
}

type Counted = Omit<DecisionFilter, "statuses">;

function useCount(state: (typeof DECISION_STATES)[number], filter: Counted, selected: string) {
  return useQuery({
    queryKey: [...KB, "decisions", "count", state.id, filter],
    queryFn: () => fetchDecisions({ ...filter, statuses: [...state.statuses] }, null, 1),
    enabled: state.id !== selected,
  }).data?.total;
}

/** The toggle's counts, which follow the search and the project filter: one row each, for its
 * total. The selected state's is its list's own total, so it isn't asked for twice. */
export function useDecisionCounts(filter: Counted, selected: DecisionState) {
  const [inForce, superseded, retired] = DECISION_STATES;
  return {
    in_force: useCount(inForce, filter, selected),
    superseded: useCount(superseded, filter, selected),
    retired: useCount(retired, filter, selected),
  };
}

const decisionKey = (id: string) => [...KB, "decision", id] as const;

export const useKbDecision = (id: string) =>
  useQuery({ queryKey: decisionKey(id), queryFn: () => fetchDecision(id) });

/** Retire, or supersede with a later decision on the key. The answer is the decision as it is now. */
export function useRetireDecision(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { reason: string; superseded_by?: string }) => retireDecision(id, body),
    onSuccess: (decision) => {
      client.setQueryData(decisionKey(id), decision);
      void client.invalidateQueries({ queryKey: [...KB, "decisions"] });
    },
  });
}

/** Note: one page of 200; a project has a handful of contract versions. Page it past that. */
export const useKbContracts = (projectId: string) =>
  useQuery({
    queryKey: [...KB, "contracts", projectId],
    queryFn: () => fetchContracts(projectId, null),
  });

export function usePurge(projectId: string, connectionId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (objects?: string[]) => purgeConnection(projectId, connectionId, objects),
    onSuccess: () => client.invalidateQueries({ queryKey: [...KB] }),
  });
}

export function useReindex(projectId: string, connectionId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => reindexConnection(projectId, connectionId),
    onSuccess: () => client.invalidateQueries({ queryKey: sourcesKey(projectId) }),
  });
}

/** After Sync now: the sources read again, and then follow the reads. */
export function useSourcesChanged(projectId: string) {
  const client = useQueryClient();
  return () => client.invalidateQueries({ queryKey: sourcesKey(projectId) });
}

/** The tab's count: the org's decisions in the toggle's three states (a stated answer, in force for
 * one request only, isn't one of them). */
const ALL_STATES = DECISION_STATES.flatMap((s) => [...s.statuses]);

export const useDecisionTotal = () =>
  useQuery({
    queryKey: [...KB, "decisions", "count", "all"],
    queryFn: () => fetchDecisions({ statuses: ALL_STATES }, null, 1),
  }).data?.total;
